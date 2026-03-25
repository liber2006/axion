module.exports = grammar({
  name: "axion",

  extras: ($) => [/\s/, $.comment],

  conflicts: ($) => [],

  rules: {
    source_file: ($) => repeat($._top_level),

    _top_level: ($) =>
      choice($.import_statement, $.function_definition, $.struct_definition),

    // ── Comments ──────────────────────────────────────────────
    comment: (_) => token(seq("#", /.*/)),

    // ── Imports ───────────────────────────────────────────────
    import_statement: ($) => seq("I", $.import_path),

    import_path: ($) =>
      seq($.identifier, repeat(seq(".", $.identifier))),

    // ── Refs (@name) ──────────────────────────────────────────
    ref: (_) => token(seq("@", /[a-zA-Z_][a-zA-Z0-9_]*/)),

    // ── Struct definition ─────────────────────────────────────
    struct_definition: ($) =>
      seq($.ref, "S", "{", commaSep1($.type), "}"),

    // ── Function definition ───────────────────────────────────
    function_definition: ($) =>
      seq(
        $.ref,
        "F",
        "(",
        commaSep($.type),
        ")",
        "->",
        $.type,
        "{",
        optional($._block_body),
        "}"
      ),

    _block_body: ($) =>
      choice(
        seq(repeat($._statement), $.implicit_return),
        repeat1($._statement)
      ),

    implicit_return: ($) => $._expression,

    // ── Types ─────────────────────────────────────────────────
    type: (_) =>
      choice("s", "i", "f", "b", "v", "J", "L", /e[0-9]+/),

    // ── Statements ────────────────────────────────────────────
    _statement: ($) =>
      choice(
        $.return_statement,
        $.for_loop,
        $.while_loop,
        $.conditional,
        $.match_statement,
        $.assignment,
        $.expression_statement
      ),

    return_statement: ($) => seq("R", $._expression, ";"),

    for_loop: ($) =>
      seq("L", "(", $.identifier, ",", $._expression, ")", "{", optional($._block_body), "}"),

    while_loop: ($) =>
      seq("W", "(", $._expression, ")", "{", optional($._block_body), "}"),

    conditional: ($) =>
      seq(
        "C",
        "(",
        $._expression,
        ")",
        "{",
        optional($._block_body),
        "}",
        optional(seq(":", "{", optional($._block_body), "}"))
      ),

    match_statement: ($) =>
      seq("M", "(", $._expression, ")", "{", commaSep1($.match_arm), "}"),

    match_arm: ($) => seq($.match_pattern, ":", $._expression),

    match_pattern: ($) => choice("_", $._expression),

    assignment: ($) =>
      seq(choice($.identifier, $.param_ref), "=", $._expression, ";"),

    expression_statement: ($) => seq($._expression, ";"),

    // ── Expressions (precedence climbing) ─────────────────────
    _expression: ($) => choice($.pipe_expression, $._ternary_or_below),

    pipe_expression: ($) =>
      prec.left(1, seq($._expression, "|>", $._expression)),

    _ternary_or_below: ($) => choice($.ternary_expression, $._comparison),

    ternary_expression: ($) =>
      prec.right(2, seq($._comparison, "?", $._expression, ":", $._expression)),

    _comparison: ($) => choice($.binary_expression, $._additive),

    _additive: ($) => choice($.additive_expression, $._multiplicative),

    _multiplicative: ($) => choice($.multiplicative_expression, $._unary),

    _unary: ($) => choice($.unary_expression, $._postfix),

    _postfix: ($) =>
      choice(
        $.call_expression,
        $.field_access,
        $.index_expression,
        $.primary_expression
      ),

    binary_expression: ($) =>
      prec.left(3, seq($._comparison, choice("==", "!=", "<", ">", "<=", ">="), $._additive)),

    additive_expression: ($) =>
      prec.left(4, seq($._additive, choice("+", "-"), $._multiplicative)),

    multiplicative_expression: ($) =>
      prec.left(5, seq($._multiplicative, choice("*", "/", "%"), $._unary)),

    unary_expression: ($) => prec(6, seq(choice("-", "!"), $._unary)),

    call_expression: ($) =>
      prec.left(7, seq($._postfix, "(", commaSep($._expression), ")")),

    field_access: ($) =>
      prec.left(7, seq($._postfix, ".", $.identifier)),

    index_expression: ($) =>
      prec.left(7, seq($._postfix, "[", $._expression, "]")),

    // ── Primary expressions ───────────────────────────────────
    primary_expression: ($) =>
      choice(
        $.string,
        $.number,
        $.boolean,
        $.param_ref,
        $.ref,
        $.ontology_call,
        $.struct_new,
        $.error_expression,
        $.lambda,
        $.list_literal,
        $.dict_literal,
        $.identifier,
        $.paren_expression
      ),

    paren_expression: ($) => seq("(", $._expression, ")"),

    // O.category.entry(args)
    ontology_call: ($) =>
      seq(
        "O",
        ".",
        $.identifier,
        ".",
        $.identifier,
        "(",
        commaSep($._expression),
        ")"
      ),

    // N.ref(args)
    struct_new: ($) =>
      seq("N", ".", $.identifier, "(", commaSep($._expression), ")"),

    // E(try, catch)
    error_expression: ($) =>
      seq("E", "(", $._expression, ",", $._expression, ")"),

    // \n{expr}
    lambda: ($) =>
      seq("\\", /[0-9]+/, "{", $._expression, "}"),

    list_literal: ($) =>
      seq("[", commaSep($._expression), "]"),

    dict_literal: ($) =>
      seq("{", commaSep($.dict_entry), "}"),

    dict_entry: ($) =>
      seq($._expression, ":", $._expression),

    // ── Terminals ─────────────────────────────────────────────
    param_ref: (_) => token(seq("a", /[0-9]+/)),

    string: (_) => token(seq('"', /[^"]*/, '"')),

    number: (_) => token(choice(/[0-9]+\.[0-9]+/, /[0-9]+/)),

    boolean: (_) => choice("true", "false"),

    identifier: (_) => /[a-zA-Z_][a-zA-Z0-9_]*/,
  },
});

function commaSep(rule) {
  return optional(commaSep1(rule));
}

function commaSep1(rule) {
  return seq(rule, repeat(seq(",", rule)));
}
