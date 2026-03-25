/*
 * Axion C Runtime — Single-header runtime for generated C code.
 * Arena allocator, dynamic list, string helpers.
 */
#ifndef AXION_RUNTIME_H
#define AXION_RUNTIME_H

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <stdarg.h>

/* ── Arena Allocator ─────────────────────────────────────── */

#define AX_ARENA_SIZE (1 << 20)  /* 1 MiB default */

typedef struct {
    char *buf;
    size_t used;
    size_t cap;
} AxArena;

static AxArena ax_arena;

static void ax_arena_init(void) {
    ax_arena.cap = AX_ARENA_SIZE;
    ax_arena.buf = (char *)malloc(ax_arena.cap);
    ax_arena.used = 0;
    if (!ax_arena.buf) { fprintf(stderr, "arena alloc failed\n"); exit(1); }
}

static void ax_arena_destroy(void) {
    free(ax_arena.buf);
    ax_arena.buf = NULL;
    ax_arena.used = ax_arena.cap = 0;
}

static void *ax_alloc(size_t n) {
    /* Align to 8 bytes */
    n = (n + 7) & ~(size_t)7;
    if (ax_arena.used + n > ax_arena.cap) {
        /* Grow arena */
        size_t new_cap = ax_arena.cap * 2;
        while (ax_arena.used + n > new_cap) new_cap *= 2;
        ax_arena.buf = (char *)realloc(ax_arena.buf, new_cap);
        if (!ax_arena.buf) { fprintf(stderr, "arena realloc failed\n"); exit(1); }
        ax_arena.cap = new_cap;
    }
    void *p = ax_arena.buf + ax_arena.used;
    ax_arena.used += n;
    return p;
}

/* ── String Helpers ──────────────────────────────────────── */

static char *ax_str_dup(const char *s) {
    size_t len = strlen(s);
    char *p = (char *)ax_alloc(len + 1);
    memcpy(p, s, len + 1);
    return p;
}

static char *ax_str_cat(const char *a, const char *b) {
    size_t la = strlen(a), lb = strlen(b);
    char *p = (char *)ax_alloc(la + lb + 1);
    memcpy(p, a, la);
    memcpy(p + la, b, lb + 1);
    return p;
}

static char *ax_str_cat3(const char *a, const char *b, const char *c) {
    return ax_str_cat(ax_str_cat(a, b), c);
}

/* Simple format: replace first {} with a string arg */
static char *ax_str_fmt_s(const char *fmt, const char *arg) {
    const char *pos = strstr(fmt, "{}");
    if (!pos) return ax_str_dup(fmt);
    size_t before = (size_t)(pos - fmt);
    size_t alen = strlen(arg);
    size_t after = strlen(pos + 2);
    char *p = (char *)ax_alloc(before + alen + after + 1);
    memcpy(p, fmt, before);
    memcpy(p + before, arg, alen);
    memcpy(p + before + alen, pos + 2, after + 1);
    return p;
}

/* Format: replace first {} with an int */
static char *ax_str_fmt_i(const char *fmt, int64_t val) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%lld", (long long)val);
    return ax_str_fmt_s(fmt, buf);
}

/* Format: replace first {} with a double */
static char *ax_str_fmt_f(const char *fmt, double val) {
    char buf[64];
    snprintf(buf, sizeof(buf), "%g", val);
    return ax_str_fmt_s(fmt, buf);
}

/* itoa via arena */
static char *ax_itoa(int64_t val) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%lld", (long long)val);
    return ax_str_dup(buf);
}

/* str.upper — returns uppercase copy */
static char *ax_str_upper(const char *s) {
    size_t len = strlen(s);
    char *p = (char *)ax_alloc(len + 1);
    for (size_t i = 0; i < len; i++)
        p[i] = (s[i] >= 'a' && s[i] <= 'z') ? s[i] - 32 : s[i];
    p[len] = '\0';
    return p;
}

/* io.read — read a line from stdin */
static char *ax_io_read(void) {
    char buf[4096];
    if (!fgets(buf, sizeof(buf), stdin)) return ax_str_dup("");
    size_t len = strlen(buf);
    if (len > 0 && buf[len - 1] == '\n') buf[--len] = '\0';
    return ax_str_dup(buf);
}

/* ── Dynamic List ────────────────────────────────────────── */

typedef struct {
    void **items;
    size_t len;
    size_t cap;
} AxList;

static AxList *ax_list_new(void) {
    AxList *l = (AxList *)ax_alloc(sizeof(AxList));
    l->cap = 8;
    l->len = 0;
    l->items = (void **)ax_alloc(sizeof(void *) * l->cap);
    return l;
}

static void ax_list_push(AxList *l, void *item) {
    if (l->len >= l->cap) {
        size_t new_cap = l->cap * 2;
        void **new_items = (void **)ax_alloc(sizeof(void *) * new_cap);
        memcpy(new_items, l->items, sizeof(void *) * l->len);
        l->items = new_items;
        l->cap = new_cap;
    }
    l->items[l->len++] = item;
}

static void *ax_list_get(AxList *l, size_t idx) {
    if (idx >= l->len) { fprintf(stderr, "list index out of bounds\n"); exit(1); }
    return l->items[idx];
}

static size_t ax_list_len(AxList *l) {
    return l->len;
}

/* ── Minimal JSON (dict-like) ────────────────────────────── */

typedef struct AxJsonPair {
    char *key;
    char *value;
} AxJsonPair;

typedef struct {
    AxJsonPair *pairs;
    size_t len;
    size_t cap;
} AxJson;

static AxJson *ax_json_new(void) {
    AxJson *j = (AxJson *)ax_alloc(sizeof(AxJson));
    j->cap = 8;
    j->len = 0;
    j->pairs = (AxJsonPair *)ax_alloc(sizeof(AxJsonPair) * j->cap);
    return j;
}

static void ax_json_set(AxJson *j, const char *key, const char *value) {
    for (size_t i = 0; i < j->len; i++) {
        if (strcmp(j->pairs[i].key, key) == 0) {
            j->pairs[i].value = ax_str_dup(value);
            return;
        }
    }
    if (j->len >= j->cap) {
        size_t new_cap = j->cap * 2;
        AxJsonPair *np = (AxJsonPair *)ax_alloc(sizeof(AxJsonPair) * new_cap);
        memcpy(np, j->pairs, sizeof(AxJsonPair) * j->len);
        j->pairs = np;
        j->cap = new_cap;
    }
    j->pairs[j->len].key = ax_str_dup(key);
    j->pairs[j->len].value = ax_str_dup(value);
    j->len++;
}

static const char *ax_json_get(AxJson *j, const char *key) {
    for (size_t i = 0; i < j->len; i++) {
        if (strcmp(j->pairs[i].key, key) == 0) return j->pairs[i].value;
    }
    return NULL;
}

#endif /* AXION_RUNTIME_H */
