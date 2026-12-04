" Vim syntax file for ZHC (老孟中文编程)
" 语言面契约 ZHC-LANG-1.0

if exists('b:current_syntax')
  finish
endif

syntax case match

syntax match zhcComment /#.*$/

syntax region zhcString start=/"/ skip=/\\./ end=/"/ contains=zhcEscape
syntax match zhcEscape /\\./ contained

syntax match zhcBranch /\%(否则如果\|否则\|如果\|则\|结束\)/
syntax match zhcLoop /\%(遍历\|记作\|循环\|当\|从\|到\|步\)/
syntax match zhcDecl /\%(定义\|设\|为\|函数\|返回\|接受\|外部\)/
syntax match zhcIO /\%(输出\|输入\)/
syntax match zhcLogic /\%(且\|或\|非\)/
syntax match zhcBit /\%(位异或\|位与\|位或\|左移\|右移\|取反\)/
syntax match zhcType /\%(无符号\|任意值\|整数\|浮点\|文本\|逻辑\|字节\|指针\|记录\|列表\|表\|空\)/
syntax match zhcBool /\%(真\|假\)/
syntax match zhcNumber /\<\d\+\.\d\+\>/
syntax match zhcNumber /\<\d\+\>/
syntax match zhcFunc /[^[:space:](),]\+(\@=/
syntax match zhcOp /<=\|>=\|==\|!=\|[+\-*/%<>]/

hi def link zhcComment Comment
hi def link zhcString String
hi def link zhcEscape SpecialChar
hi def link zhcBranch Keyword
hi def link zhcLoop Repeat
hi def link zhcDecl Keyword
hi def link zhcIO Keyword
hi def link zhcLogic Operator
hi def link zhcBit Operator
hi def link zhcType Type
hi def link zhcBool Constant
hi def link zhcNumber Number
hi def link zhcFunc Function
hi def link zhcOp Operator

let b:current_syntax = 'zhc'
