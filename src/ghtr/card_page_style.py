"""The card page's fixed look (release 24): fonts, colours in both themes and class names, taken from the page the owner
agreed for cards A and B (the research session's card page of 2026-12-02, as republished for card R on 2026-12-04);
the owner adjusted the Georgian label's size. Changed only by a release."""

TITLE = "Experiment card"

FONTS = ("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;600"
         "&family=Noto+Sans+Georgian:wght@400;500&display=swap")

STYLE = """
:root{
  --bg:#f5f6f8; --surface:#ffffff; --fg:#18202b; --muted:#5b6675; --line:#d9dee6;
  --accent:#1d5fa6; --accent-soft:#e4eef9; --warn:#9a5b00; --warn-soft:#fbefd6; --ok:#1c6b4a; --ok-soft:#dff2e8;
  --mask:#c9ced6;
  --display:"Space Grotesk","Inter",system-ui,sans-serif; --body:"Inter",system-ui,-apple-system,"Segoe UI",sans-serif;
  --geo:"Noto Sans Georgian","Inter",system-ui,sans-serif;
}
@media (prefers-color-scheme: dark){ :root:not([data-theme="light"]){
  --bg:#12161c; --surface:#1a2029; --fg:#e7ecf2; --muted:#9aa6b6; --line:#2c3542;
  --accent:#7db4f0; --accent-soft:#1b2c42; --warn:#f0b859; --warn-soft:#3a2c10; --ok:#74cfa3; --ok-soft:#15301f; --mask:#4a5462; color-scheme:dark } }
:root[data-theme="dark"]{
  --bg:#12161c; --surface:#1a2029; --fg:#e7ecf2; --muted:#9aa6b6; --line:#2c3542;
  --accent:#7db4f0; --accent-soft:#1b2c42; --warn:#f0b859; --warn-soft:#3a2c10; --ok:#74cfa3; --ok-soft:#15301f; --mask:#4a5462; color-scheme:dark }
body{background:var(--bg);color:var(--fg);font-family:var(--body);font-size:15px;line-height:1.55}
.page{max-width:920px;margin:0 auto;padding-block:28px 64px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:28px}
h1{font-family:var(--display);font-size:1.9rem;line-height:1.15;margin:0;text-wrap:balance}
h2{font-family:var(--display);font-size:1.2rem;margin:0 0 10px;text-wrap:balance}
h3{font-size:1rem;margin:16px 0 6px}
p{margin:0 0 10px;max-width:68ch} ul{margin:0;padding-left:1.15em;display:flex;flex-direction:column;gap:6px;max-width:70ch}
.eyebrow{font-size:.74rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin-bottom:6px}
section{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:20px 22px;min-width:0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;color:var(--muted);font-size:.78rem;letter-spacing:.04em;text-transform:uppercase}
td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap} th.n{text-align:right}
tr:last-child td{border-bottom:0}
.note{color:var(--muted);font-size:.88rem}
.kind{margin-top:28px;padding-top:14px;border-top:2px solid var(--line)} .kind h3{font-size:1.05rem;margin:0 0 2px;font-family:var(--body);font-weight:600}
.sample{border-top:1px solid var(--line);padding:12px 0;display:flex;flex-direction:column;gap:6px;min-width:0}
.strip{overflow-x:auto;background:var(--bg);border-radius:6px;padding:6px}
.strip img{display:block;max-width:none;height:auto;border-radius:3px}
.label{font-family:var(--geo);font-size:1.3rem;line-height:1.45;overflow-wrap:anywhere}
.label .m{background:var(--mask);color:transparent;border-radius:3px;user-select:none}
.meta{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:.8rem;color:var(--muted);font-variant-numeric:tabular-nums}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px 28px}
.two div{min-width:0}
.k{font-size:.78rem;color:var(--muted);letter-spacing:.04em;text-transform:uppercase} .v{font-weight:500}
.old{font-family:var(--geo);font-size:1.05rem;line-height:1.4;color:var(--muted);overflow-wrap:anywhere}
.oldk{font-family:var(--body);font-size:.78rem;letter-spacing:.03em}
"""
