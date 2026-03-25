//! In-memory data store with optional JSON file persistence.

use serde::{de::DeserializeOwned, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;
use std::sync::Mutex;

/// Thread-safe in-memory store with optional JSON persistence.
pub struct Store {
    data: Mutex<HashMap<String, HashMap<String, serde_json::Value>>>,
    data_dir: Option<PathBuf>,
}

impl Store {
    pub fn new(data_dir: Option<&str>) -> Self {
        let data_dir = data_dir.map(PathBuf::from);
        let mut data = HashMap::new();
        for collection in &["posts", "tags", "comments", "users"] {
            data.insert(collection.to_string(), HashMap::new());
        }

        let store = Store {
            data: Mutex::new(data),
            data_dir: data_dir.clone(),
        };

        if let Some(ref dir) = store.data_dir {
            fs::create_dir_all(dir).ok();
            store.load();
        }

        store
    }

    fn load(&self) {
        let Some(ref dir) = self.data_dir else { return };
        let mut data = self.data.lock().unwrap();
        for collection in data.keys().cloned().collect::<Vec<_>>() {
            let path = dir.join(format!("{collection}.json"));
            if path.exists() {
                if let Ok(content) = fs::read_to_string(&path) {
                    if let Ok(parsed) = serde_json::from_str(&content) {
                        data.insert(collection, parsed);
                    }
                }
            }
        }
    }

    fn persist(&self, collection: &str) {
        let Some(ref dir) = self.data_dir else { return };
        let data = self.data.lock().unwrap();
        if let Some(col) = data.get(collection) {
            let path = dir.join(format!("{collection}.json"));
            if let Ok(json) = serde_json::to_string_pretty(col) {
                fs::write(path, json).ok();
            }
        }
    }

    pub fn get<T: DeserializeOwned>(&self, collection: &str, id: &str) -> Option<T> {
        let data = self.data.lock().unwrap();
        data.get(collection)?
            .get(id)
            .and_then(|v| serde_json::from_value(v.clone()).ok())
    }

    pub fn get_all<T: DeserializeOwned>(&self, collection: &str) -> Vec<T> {
        let data = self.data.lock().unwrap();
        data.get(collection)
            .map(|col| {
                col.values()
                    .filter_map(|v| serde_json::from_value(v.clone()).ok())
                    .collect()
            })
            .unwrap_or_default()
    }

    pub fn put<T: Serialize>(&self, collection: &str, id: &str, item: &T) {
        let value = serde_json::to_value(item).unwrap();
        let mut data = self.data.lock().unwrap();
        data.entry(collection.to_string())
            .or_default()
            .insert(id.to_string(), value);
        drop(data);
        self.persist(collection);
    }

    pub fn delete(&self, collection: &str, id: &str) -> bool {
        let mut data = self.data.lock().unwrap();
        let removed = data
            .get_mut(collection)
            .map(|col| col.remove(id).is_some())
            .unwrap_or(false);
        drop(data);
        if removed {
            self.persist(collection);
        }
        removed
    }

    pub fn query<T, F>(&self, collection: &str, predicate: F) -> Vec<T>
    where
        T: DeserializeOwned,
        F: Fn(&T) -> bool,
    {
        let data = self.data.lock().unwrap();
        data.get(collection)
            .map(|col| {
                col.values()
                    .filter_map(|v| serde_json::from_value::<T>(v.clone()).ok())
                    .filter(|item| predicate(item))
                    .collect()
            })
            .unwrap_or_default()
    }
}
