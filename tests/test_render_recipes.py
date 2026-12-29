"""v0.37.0 S7: the rendered recipes are exactly what tools/render_recipes.py makes of their sources, and no
generated section follows a recipe's Verify."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f'render_test_{name}', ROOT / 'tools' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


renderer = load('render_recipes')


class ShippedRenderTests(unittest.TestCase):
    """Each shipped rendered recipe equals the renderer's output for its source and series."""

    def test_every_rendered_file_equals_the_renderer_output(self):
        rendered = renderer.render_tree(ROOT, load('odoo_versions').recipe_series())
        self.assertTrue(rendered)
        for path, text in rendered.items():
            with self.subTest(file=path):
                self.assertEqual((ROOT / path).read_text(encoding='utf-8'), text)
                self.assertNotIn('## Changed from', text)
                self.assertTrue(text.endswith('\n') and not text.endswith('\n\n'))


if __name__ == '__main__':
    unittest.main()
