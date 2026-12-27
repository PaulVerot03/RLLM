"""Put everything into one page: index.html. It loads nothing from other sites."""
from pathlib import Path

here = Path(__file__).parent
page = (here / "page.html").read_text()
for name, file in (("STYLE", "style.css"), ("POLICY", "policy.json"), ("RECORDED", "recorded.json"), ("SITES", "sites.json"), ("TRAINED", "agents.json"), ("ENGINE", "engine.js"), ("RL", "rl.js"), ("MOUNTAIN", "mountain.js"), ("RLVIEW", "rlview.js"), ("APP", "app.js"), ("MESH", "mesh.js"), ("MESHVIEW", "meshview.js")):
    # "</" would end the script early. The recorded answers are text from an LLM, so this matters.
    text = (here / file).read_text()
    page = page.replace(f"/*{name}*/", text.replace("</", "<\\/") if file.endswith("json") else text)
(here / "index.html").write_text(page)
