# Biliary reader linked from the liver investigations (2026-11-30)

The project owner asked for the biliary reader to be linked from the liver investigations. `web/app.js` now shows the
reader's card on the pages of `ra.liver-masses` and `ra.liver-lirads`, and the card's text names the common hepatic and
common bile ducts. `runtime-inverse.json` is the exact line inverse of that change; older history checks peel it first
(`tools/liver_biliary_link_compatibility.py`).

The bindings that follow from the link are recorded in `docs/liver-duct-part-bindings-20261130`.
