# Customer report fonts

Unmodified NanumGothic Regular/Bold from the official Google Fonts repository provide all 11,172 modern Hangul syllables. Unmodified Noto Sans Regular from the official Noto font archive supplies Greek scientific characters missing in NanumGothic (including Greek μ, α, β and Δ).

Both are redistributed under SIL Open Font License 1.1. See OFL.txt and OFL-NotoSans.txt for complete copyright and license terms. These licenses apply to the font assets separately from the application license. Font files were not manually subsetted or renamed; ReportLab performs normal PDF embedding/subsetting.

manifest.json records exact upstream URLs, byte sizes and SHA256 values. Customer report PDF and PNG renderers use these same bundled TrueType files and cmap coverage. They do not fall back silently to a host font that lacks Korean. Unsupported codepoints produce an actionable rendering error; source JSON remains exportable.
