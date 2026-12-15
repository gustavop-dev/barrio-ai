"""Installed-source contract check, executed by CI after uv sync. Never starts a browser or an LLM."""
import importlib.util
import inspect
import unittest
from importlib.metadata import version
from pathlib import Path

@unittest.skipUnless(importlib.util.find_spec('browser_use'), 'browser-use 1.0.12 no está disponible en este entorno')
class InstalledContractTests(unittest.TestCase):
    def test_pinned_api_and_removed_done_flag(self):
        from browser_use import Agent, Browser, ChatAnthropic, Tools
        from browser_use.tools import ActionResult
        self.assertEqual(version('browser-use'),'1.0.12')
        self.assertTrue({'allowed_domains','cdp_url','keep_alive'}<=set(inspect.signature(Browser).parameters))
        self.assertTrue({'tools','sensitive_data','workspace','output_model_schema'}<=set(inspect.signature(Agent).parameters))
        self.assertTrue({'max_steps','timeout'}<=set(inspect.signature(Agent.run).parameters))
        self.assertIn('is_done',Path(inspect.getfile(ActionResult)).read_text())
        with self.assertRaises(TypeError):ActionResult(is_done=True)
        tools=Tools()
        @tools.action('Synthetic tool; no external effects')
        def synthetic(value:str)->str:return value
        self.assertEqual(tools.functions[0].name,'synthetic')
