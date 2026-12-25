"""Every script of the pages parses as a module, and only imports names the other module exports. (The pages have no
build step: without this a slip in one file is an empty page.)"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).parent.parent / "jobhunt" / "web"
MODULES = sorted(WEB.rglob("*.js"))


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_every_script_parses_as_a_module():
    script = """const vm = require('node:vm'), fs = require('node:fs');
      for (const f of JSON.parse(process.argv[1])) try { new vm.SourceTextModule(fs.readFileSync(f, 'utf8'), {identifier: f}); } catch (e) { console.log(f + ': ' + e.message); }"""
    run = subprocess.run(["node", "--no-warnings", "--experimental-vm-modules", "-e", script, json.dumps([str(m) for m in MODULES])],
                         capture_output=True, text=True, timeout=30)
    assert (run.returncode, run.stdout) == (0, ""), run.stdout + run.stderr


def test_every_imported_name_is_exported():
    exported = {}
    for module in MODULES:
        text = module.read_text(encoding="utf-8")
        names = set(re.findall(r"^export (?:async )?(?:function\*?|const|let|class) ([\w$]+)", text, re.M))
        for group in re.findall(r"^export \{([^}]*)\}", text, re.M):
            names |= {part.split(" as ")[-1].strip() for part in group.split(",")}
        exported[module.resolve()] = names
    missing = []
    for module in MODULES:
        for group, source in re.findall(r"^import \{([^}]*)\} from '(\.[^']+)'", module.read_text(encoding="utf-8"), re.M):
            known = exported[(module.parent / source).resolve()]
            missing += [f"{module.name}: {name} from {source}" for name in (part.split(" as ")[0].strip() for part in group.split(","))
                        if name and name not in known]
    assert missing == []
