#![allow(dead_code)]
//! Axion compiler CLI — compiles `.ax` files to optimized native binaries via C.
//!
//! # Usage
//! ```text
//! axionc <command> [options] <file>
//!
//! Commands:
//!     build     Compile .ax to native binary (via C + clang/gcc)
//!     emit-c    Emit optimized C code
//!     check     Validate .ax against .spec
//!     run       Compile and execute
//!
//! Options:
//!     --spec <file>     Spec file for optimization hints
//!     --ont <file>      Ontology file
//!     -o <output>       Output path
//!     -O <0|1|2|3>      Optimization level (default: 3)
//!     --cc <compiler>   C compiler (default: auto-detect clang/gcc)
//!     --time            Print compilation timing
//! ```

mod ast;
mod lexer;
mod parser;
mod preprocess;
mod codegen_c;
mod analyzer;
mod spec_parser;
mod ont_parser;

use std::env;
use std::fs;
use std::io::Write;
use std::path::Path;
use std::process::Command;
use std::time::Instant;

fn main() {
    let args: Vec<String> = env::args().collect();

    if args.len() < 2 {
        print_usage();
        std::process::exit(1);
    }

    let result = match args[1].as_str() {
        "build" => cmd_build(&args[2..]),
        "emit-c" => cmd_emit_c(&args[2..]),
        "check" => cmd_check(&args[2..]),
        "run" => cmd_run(&args[2..]),
        "--help" | "-h" => { print_usage(); Ok(()) }
        other => {
            eprintln!("Unknown command: {}", other);
            print_usage();
            std::process::exit(1);
        }
    };

    if let Err(e) = result {
        eprintln!("error: {}", e);
        std::process::exit(1);
    }
}

fn print_usage() {
    eprintln!("Axion compiler v{}", env!("CARGO_PKG_VERSION"));
    eprintln!();
    eprintln!("USAGE:");
    eprintln!("    axionc <command> [options] <file>");
    eprintln!();
    eprintln!("COMMANDS:");
    eprintln!("    build     Compile .ax to native binary (via C + clang/gcc)");
    eprintln!("    emit-c    Emit optimized C code");
    eprintln!("    check     Validate .ax against .spec");
    eprintln!("    run       Compile and execute");
    eprintln!();
    eprintln!("OPTIONS:");
    eprintln!("    --spec <file>     Spec file for optimization hints");
    eprintln!("    --ont <file>      Ontology file");
    eprintln!("    -o <output>       Output path");
    eprintln!("    -O <0|1|2|3>      Optimization level (default: 3)");
    eprintln!("    --cc <compiler>   C compiler (default: auto-detect clang/gcc)");
    eprintln!("    --time            Print compilation timing");
}

/// Parsed CLI options.
struct Opts {
    input: String,
    output: Option<String>,
    spec: Option<String>,
    _ont: Option<String>,
    opt_level: u8,
    cc: Option<String>,
    time: bool,
}

fn parse_opts(args: &[String]) -> Result<Opts, String> {
    let mut input = None;
    let mut output = None;
    let mut spec = None;
    let mut ont = None;
    let mut opt_level = 3u8;
    let mut cc = None;
    let mut time = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--spec" => { i += 1; spec = Some(args.get(i).ok_or("--spec requires a value")?.clone()); }
            "--ont" => { i += 1; ont = Some(args.get(i).ok_or("--ont requires a value")?.clone()); }
            "-o" => { i += 1; output = Some(args.get(i).ok_or("-o requires a value")?.clone()); }
            "-O" => { i += 1; opt_level = args.get(i).ok_or("-O requires a value")?.parse().map_err(|_| "Invalid opt level")?; }
            "--cc" => { i += 1; cc = Some(args.get(i).ok_or("--cc requires a value")?.clone()); }
            "--time" => { time = true; }
            s if !s.starts_with('-') => { input = Some(s.to_string()); }
            other => { return Err(format!("Unknown option: {}", other)); }
        }
        i += 1;
    }

    Ok(Opts {
        input: input.ok_or("No input file specified")?,
        output,
        spec,
        _ont: ont,
        opt_level,
        cc,
        time,
    })
}

/// Compile an .ax file to a native binary.
fn cmd_build(args: &[String]) -> Result<(), String> {
    let opts = parse_opts(args)?;
    let t0 = Instant::now();

    // Read and preprocess
    let source = fs::read_to_string(&opts.input)
        .map_err(|e| format!("Cannot read {}: {}", opts.input, e))?;
    let source = preprocess::expand_dictionaries(&source)?;

    // Parse
    let module = parser::parse_ax(&source)?;

    // Optional spec
    let spec = if let Some(ref spec_path) = opts.spec {
        let spec_src = fs::read_to_string(spec_path)
            .map_err(|e| format!("Cannot read spec {}: {}", spec_path, e))?;
        Some(spec_parser::parse_spec(&spec_src)?)
    } else {
        None
    };

    let t_parse = t0.elapsed();

    // Generate C
    let c_code = codegen_c::generate_c(&module, spec.as_ref());
    let t_codegen = t0.elapsed();

    // Write temp C file
    let c_path = std::env::temp_dir().join("axionc_output.c");
    let mut f = fs::File::create(&c_path)
        .map_err(|e| format!("Cannot create temp file: {}", e))?;
    f.write_all(c_code.as_bytes())
        .map_err(|e| format!("Cannot write temp file: {}", e))?;

    // Determine output path
    let out_path = opts.output.unwrap_or_else(|| {
        let p = Path::new(&opts.input);
        p.file_stem()
            .map(|s| s.to_string_lossy().to_string())
            .unwrap_or_else(|| "a.out".to_string())
    });

    // Find C compiler
    let cc = opts.cc.unwrap_or_else(|| find_cc());
    let opt_flag = format!("-O{}", opts.opt_level);

    let status = Command::new(&cc)
        .args([
            c_path.to_str().unwrap(),
            "-o", &out_path,
            &opt_flag,
            "-std=gnu11",
            "-Wall",
            "-Wno-unused-function",
            "-Wno-unused-variable",
        ])
        .status()
        .map_err(|e| format!("Failed to invoke {}: {}", cc, e))?;

    let t_total = t0.elapsed();

    if !status.success() {
        return Err(format!("{} exited with status {}", cc, status));
    }

    if opts.time {
        eprintln!("Parse:   {:?}", t_parse);
        eprintln!("Codegen: {:?}", t_codegen - t_parse);
        eprintln!("CC:      {:?}", t_total - t_codegen);
        eprintln!("Total:   {:?}", t_total);
    }

    eprintln!("Compiled {} -> {} ({} functions, {} lines C)",
        opts.input, out_path, module.functions.len(), c_code.lines().count());

    Ok(())
}

/// Emit optimized C code to stdout or a file.
fn cmd_emit_c(args: &[String]) -> Result<(), String> {
    let opts = parse_opts(args)?;
    let t0 = Instant::now();

    let source = fs::read_to_string(&opts.input)
        .map_err(|e| format!("Cannot read {}: {}", opts.input, e))?;
    let source = preprocess::expand_dictionaries(&source)?;
    let module = parser::parse_ax(&source)?;

    let spec = if let Some(ref spec_path) = opts.spec {
        let spec_src = fs::read_to_string(spec_path)
            .map_err(|e| format!("Cannot read spec: {}", e))?;
        Some(spec_parser::parse_spec(&spec_src)?)
    } else {
        None
    };

    let c_code = codegen_c::generate_c(&module, spec.as_ref());

    if let Some(ref out) = opts.output {
        fs::write(out, &c_code)
            .map_err(|e| format!("Cannot write {}: {}", out, e))?;
    } else {
        print!("{}", c_code);
    }

    if opts.time {
        eprintln!("Total: {:?}", t0.elapsed());
    }

    Ok(())
}

/// Validate an .ax file against a .spec file.
fn cmd_check(args: &[String]) -> Result<(), String> {
    let opts = parse_opts(args)?;
    let source = fs::read_to_string(&opts.input)
        .map_err(|e| format!("Cannot read {}: {}", opts.input, e))?;
    let source = preprocess::expand_dictionaries(&source)?;
    let module = parser::parse_ax(&source)?;

    let spec_path = opts.spec.ok_or("--spec is required for check command")?;
    let spec_src = fs::read_to_string(&spec_path)
        .map_err(|e| format!("Cannot read spec: {}", e))?;
    let spec = spec_parser::parse_spec(&spec_src)?;

    // Check that all spec functions exist in module
    let mut errors = Vec::new();
    for spec_fn in &spec.functions {
        if !module.functions.iter().any(|f| f.name == spec_fn.name) {
            errors.push(format!("Function @{} declared in spec but not found in source", spec_fn.name));
        }
    }

    if errors.is_empty() {
        eprintln!("Check passed: {} functions verified against spec", module.functions.len());
        Ok(())
    } else {
        for e in &errors {
            eprintln!("  {}", e);
        }
        Err(format!("{} check errors", errors.len()))
    }
}

/// Compile and immediately run the program.
fn cmd_run(args: &[String]) -> Result<(), String> {
    let opts = parse_opts(args)?;
    let tmp_out = std::env::temp_dir().join("axionc_run");
    let out_str = tmp_out.to_str().unwrap().to_string();

    // Build with temp output
    let mut build_args = args.to_vec();
    // Remove any existing -o flag
    let mut i = 0;
    while i < build_args.len() {
        if build_args[i] == "-o" && i + 1 < build_args.len() {
            build_args.remove(i);
            build_args.remove(i);
        } else {
            i += 1;
        }
    }
    build_args.push("-o".to_string());
    build_args.push(out_str.clone());

    cmd_build(&build_args)?;

    // Run
    let status = Command::new(&out_str)
        .status()
        .map_err(|e| format!("Failed to run: {}", e))?;

    if !status.success() {
        return Err(format!("Program exited with status {}", status));
    }

    // Cleanup
    let _ = fs::remove_file(&tmp_out);
    let _ = opts; // suppress unused warning

    Ok(())
}

/// Auto-detect the best available C compiler.
fn find_cc() -> String {
    for cc in &["clang", "gcc", "cc"] {
        if Command::new(cc).arg("--version").output().is_ok() {
            return cc.to_string();
        }
    }
    "cc".to_string()
}
