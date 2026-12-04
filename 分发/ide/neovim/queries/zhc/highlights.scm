; ZHC treesitter highlights（若语法树缺失，请改用 syntax/zhc.vim）
[(comment) @comment]
[(string) @string]
(escape_sequence) @string.escape
[(if) (elseif) (else) (then) (end)] @keyword.conditional
[(while) (for) (from) (to) (step) (foreach) (as)] @keyword.repeat
[(let) (set) (as_assign) (func) (return) (accept) (extern)] @keyword
[(out) (input)] @function.builtin
[(and_op) (or_op) (not_op)] @keyword.operator
[(true) (false)] @boolean
(type) @type.builtin
(number) @number
(call_expression function: (identifier) @function.call)
[(binary_expression) (unary_expression)] @operator
