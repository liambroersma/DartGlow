import ast
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock

def action_namespace():
    tree=ast.parse((Path(__file__).parents[1]/'dartglow/auth.py').read_text())
    body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main']
    ns={};exec(compile(ast.Module(body=body,type_ignores=[]),'auth.py','exec'),ns)
    return ns

class AuthTests(unittest.TestCase):
    def run_case(self,responses,cooldown=None,active=True):
        ns=action_namespace(); process=Mock();check=Mock(side_effect=responses)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'cooldown'
            if cooldown is not None:path.write_text(str(cooldown))
            ns.update(CFG={'auth_confirm_seconds':15,'auth_cooldown':600},
                      caller_active=lambda:active,check=check,COOLDOWN=path,
                      time=types.SimpleNamespace(monotonic=lambda:1000,sleep=Mock()),
                      sys=types.SimpleNamespace(argv=[]),subprocess=process)
            ns['main']()
        return process,check
    def test_double_401_same_token_restarts(self):
        p,c=self.run_case([(401,'private'),(401,'private')]);self.assertEqual(c.call_count,2)
        self.assertIn('dartglow-caller.service',p.run.call_args.args[0])
    def test_rotated_token_does_not_restart(self):
        p,c=self.run_case([(401,'old'),(401,'new')]);p.run.assert_not_called()
    def test_network_failure_does_not_restart(self):
        p,c=self.run_case([(None,None)]);p.run.assert_not_called();self.assertEqual(c.call_count,1)
    def test_recovered_auth_does_not_restart(self):
        p,c=self.run_case([(401,'old'),(200,'old')]);p.run.assert_not_called()
    def test_cooldown(self):
        p,c=self.run_case([(401,'private'),(401,'private')],cooldown=900);p.run.assert_not_called()
    def test_stopped_caller_untouched(self):
        p,c=self.run_case([],active=False);p.run.assert_not_called();c.assert_not_called()
