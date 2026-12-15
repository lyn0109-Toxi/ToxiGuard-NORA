from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RuntimeRefreshRegressionTests(unittest.TestCase):
    def run_isolated(self, script: str) -> None:
        with tempfile.TemporaryDirectory(prefix="ntr-runtime-refresh-") as data_dir:
            completed = subprocess.run(
                [sys.executable, "-B", "-c", script],
                cwd=ROOT,
                env={**os.environ, "NORA_DATA_DIR": data_dir, "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_cold_start_and_unchanged_rerun_keep_the_current_generation(self) -> None:
        self.run_isolated("""
import sys
from scripts.smoke_streamlit_stub import STUB, run_page
assert 'nora' not in sys.modules
run_page('overview', clear_state=True)
package = sys.modules['nora']
claims = sys.modules['nora.assertions']
fingerprint = package.__nora_source_fingerprint__
assert len(fingerprint) == 64
project_id = STUB.session_state['nora_project'].project_id
lock = STUB._nora_runtime_import_lock
run_page('overview')
assert sys.modules['nora'] is package
assert sys.modules['nora.assertions'] is claims
assert sys.modules['nora'].__nora_source_fingerprint__ == fingerprint
assert STUB._nora_runtime_import_lock is lock
assert STUB.session_state['nora_project'].project_id == project_id
""")

    def test_unmarked_same_version_module_missing_a_new_import_refreshes(self) -> None:
        self.run_isolated("""
import sys
from scripts.smoke_streamlit_stub import STUB, run_page
sys.modules['streamlit'] = STUB
import nora
import nora.assertions
old_package, old_claims = nora, nora.assertions
version = nora.__version__
del old_claims.coerce_numeric_value
run_page('overview', clear_state=True)
assert sys.modules['nora'] is not old_package
assert sys.modules['nora.assertions'] is not old_claims
assert sys.modules['nora'].__version__ == version
assert sys.modules['nora.assertions'].coerce_numeric_value('3.7', 'int') is None
assert sys.modules['nora.assertions'].coerce_numeric_value('9007199254740993', 'int') == 9007199254740993
""")

    def test_stale_fingerprint_refreshes_even_with_the_same_public_symbols(self) -> None:
        self.run_isolated("""
import sys
from scripts.smoke_streamlit_stub import STUB, run_page
run_page('overview', clear_state=True)
old_package = sys.modules['nora']
old_claims = sys.modules['nora.assertions']
version = old_package.__version__
old_package.__nora_source_fingerprint__ = 'obsolete-source-generation'
old_claims.coerce_numeric_value = lambda *args: 'obsolete implementation'
project_id = STUB.session_state['nora_project'].project_id
run_page('overview')
assert sys.modules['nora'] is not old_package
assert sys.modules['nora.assertions'] is not old_claims
assert sys.modules['nora'].__version__ == version
assert sys.modules['nora.assertions'].coerce_numeric_value('3.7', 'int') is None
assert STUB.session_state['nora_project'].project_id == project_id
""")

    def test_resources_clear_only_on_refresh_and_live_data_migrates(self) -> None:
        self.run_isolated("""
import sys
import streamlit as st
from streamlit.testing.v1 import AppTest

@st.cache_resource
def resource_token():
    return object()

initial_token = resource_token()
app = AppTest.from_file('streamlit_app.py', default_timeout=30).run()
assert not app.exception, [item.message for item in app.exception]
assert resource_token() is initial_token
old_package = sys.modules['nora']
project = app.session_state['nora_project']
project.assessment_input.context_of_use.question_of_interest = 'Keep live edits across a source refresh'
old_package.__nora_source_fingerprint__ = 'old-generation-with-cached-resources'
app.run()
assert not app.exception, [item.message for item in app.exception]
fresh_token = resource_token()
assert fresh_token is not initial_token
fresh_package = sys.modules['nora']
assert fresh_package is not old_package
assert app.session_state['nora_project'].project_id == project.project_id
assert app.session_state['nora_project'].assessment_input.context_of_use.question_of_interest == 'Keep live edits across a source refresh'
app.run()
assert not app.exception, [item.message for item in app.exception]
assert resource_token() is fresh_token
assert sys.modules['nora'] is fresh_package
""")

    def test_inflight_old_store_factory_cannot_poison_a_new_generation(self) -> None:
        self.run_isolated("""
import ast
import os
from pathlib import Path
import streamlit as st
from typing import Any

path = Path('streamlit_app.py').resolve()
tree = ast.parse(path.read_text())
names = {'_get_store_for_generation', 'get_store'}
nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
assert len(nodes) == 2
code = compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec')
st.session_state['_ntr_workspace_db'] = str(Path(os.environ['NORA_DATA_DIR']) / 'generation.sqlite')

class OldStore:
    def __init__(self, path):
        self.generation = 'old'

class NewStore:
    def __init__(self, path):
        self.generation = 'new'

def load(cls, generation):
    namespace = {'st': st, 'Path': Path, 'os': os, 'APP_ROOT': Path.cwd(),
                 'ProjectStore': cls, 'Any': Any, '__name__': '__main__',
                 '_NORA_SOURCE_GENERATION': generation}
    exec(code, namespace)
    return namespace['get_store'], namespace

old_getter, old_namespace = load(OldStore, 'old-source')
assert old_getter().generation == 'old'
st.cache_resource.clear()
# An old in-flight caller can recreate its resource after the clear.
assert old_getter().generation == 'old'
new_getter, new_namespace = load(NewStore, 'new-source')
fresh = new_getter()
assert fresh.generation == 'new'
# Even replacement of entry-point globals cannot change the old caller's key.
old_namespace['_NORA_SOURCE_GENERATION'] = 'new-source'
old_namespace['_get_store_for_generation'] = new_namespace['_get_store_for_generation']
assert old_getter().generation == 'old'
assert new_getter() is fresh
""")

    def test_different_workspace_paths_never_share_a_cached_store(self) -> None:
        self.run_isolated("""
import ast
import os
from pathlib import Path
import streamlit as st
from typing import Any

path = Path('streamlit_app.py').resolve()
tree = ast.parse(path.read_text())
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {'_get_store_for_generation', 'get_store'}]
code = compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec')
created = []
class Store:
    def __init__(self, path):
        self.path = path
        created.append(path)
namespace = {'st': st, 'Path': Path, 'os': os, 'APP_ROOT': Path.cwd(), 'Any': Any,
             'ProjectStore': Store, '__name__': '__main__', '_NORA_SOURCE_GENERATION': 'same-source'}
exec(code, namespace)
get_store = namespace['get_store']
st.session_state.pop('_ntr_workspace_db', None)
try:
    get_store()
except PermissionError:
    pass
else:
    raise AssertionError('Storage opened before access selection')
assert not created
base = Path(os.environ['NORA_DATA_DIR'])
st.session_state['_ntr_workspace_db'] = str(base/'identity-a'/'projects.db')
a = get_store()
st.session_state['_ntr_workspace_db'] = str(base/'identity-b'/'projects.db')
b = get_store()
assert a is not b and a.path != b.path
st.session_state['_ntr_workspace_db'] = str(base/'identity-a'/'projects.db')
assert get_store() is a
assert len(created) == 2
""")


if __name__ == "__main__":
    unittest.main()
