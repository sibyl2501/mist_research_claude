-- 卒論用の小さなフィルター
--
-- 1. 日本語の文と文の間の改行を空白にしない。
--    原稿は「1文1行」で書くが、pandoc は段落内の改行を空白に変える。
--    pandoc の east_asian_line_breaks 拡張は Quarto では効かないので、ここで同じことをする。
-- 2. HTML では、リポジトリ直下の fig/ の図を、本の出力先にコピーした fig/ から読む。
--    （コピーは copy_figs.py が render の後に行う。docx では元の ../fig/ をそのまま埋め込む）

local function is_wide(cp)
  return cp and (
    (cp >= 0x2E80 and cp <= 0x9FFF) or   -- CJK 部首、句読点、ひらがな、カタカナ、漢字
    (cp >= 0xF900 and cp <= 0xFAFF) or   -- CJK 互換漢字
    (cp >= 0xFF00 and cp <= 0xFFEF)      -- 全角英数・記号
  )
end

local function last_cp(s)
  local ok, cp = pcall(function() return utf8.codepoint(s, utf8.offset(s, -1)) end)
  if ok then return cp end
end

local function first_cp(s)
  local ok, cp = pcall(function() return utf8.codepoint(s, 1) end)
  if ok then return cp end
end

function Inlines(inlines)
  for i = #inlines - 1, 2, -1 do
    if inlines[i].t == "SoftBreak" then
      local a, b = inlines[i - 1], inlines[i + 1]
      if a.t == "Str" and b.t == "Str" and is_wide(last_cp(a.text)) and is_wide(first_cp(b.text)) then
        inlines:remove(i)
      end
    end
  end
  return inlines
end

function Image(img)
  if quarto and quarto.doc.is_format("html") and img.src:sub(1, 7) == "../fig/" then
    img.src = img.src:sub(4)
  end
  return img
end
