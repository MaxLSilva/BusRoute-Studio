"""Guardas do sistema visual (docs/agentes-ui.md).

Estes testes nao olham a estetica: garantem que as regras que mantem a
interface coerente entre temas nao se perdem a medida que se acrescentam
ecras. Se um agente escrever `#2a2f3a` num widget, o teste falha e diz onde.
"""
import ast
import pathlib
import re
import unittest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
UI = RAIZ / "ui"

# cores de mapa: um mundo a parte, com paleta propria (ver basemap.py)
TOLERADOS = {"theme.py", "basemap.py", "haulmpmap.py", "hudwindow.py"}
NEUTRAS = {"#ffffff", "#000000"}
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _ficheiros():
    return sorted(p for p in UI.glob("*.py"))


class CoresTest(unittest.TestCase):
    def test_sem_cores_literais_fora_dos_tokens(self):
        problemas = []
        for caminho in _ficheiros():
            if caminho.name in TOLERADOS:
                continue
            for n, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), 1):
                for cor in HEX.findall(linha):
                    if cor.lower() in NEUTRAS:
                        continue
                    problemas.append("%s:%d  %s" % (caminho.name, n, linha.strip()))
        self.assertEqual(problemas, [], "usa T.* em vez de cores literais:\n" + "\n".join(problemas))

    def test_texto_sobre_acento_usa_token(self):
        # o antigo #12151b era texto escuro sobre ambar; com acento indigo ou
        # terracota (temas claros) ficava ilegivel.
        for caminho in _ficheiros():
            if caminho.name == "theme.py":
                continue
            texto = caminho.read_text(encoding="utf-8")
            self.assertNotIn("#12151b", texto, "%s: usa T.ON_ACCENT" % caminho.name)
            self.assertNotIn("#10151c", texto, "%s: usa T.ON_ACCENT" % caminho.name)


class ComponentesTest(unittest.TestCase):
    # dialogo de save ainda usa grab (pendente: rever com o agente de ecras);
    # qualquer ficheiro novo que apareca com grab falha o teste.
    GRAB_CONHECIDO = {"savedialog.py"}

    def test_sem_grab_set(self):
        # neste Tk 9/Windows um grab no Toplevel rebenta o processo ao fechar
        for caminho in _ficheiros():
            if caminho.name in self.GRAB_CONHECIDO:
                continue
            self.assertNotIn("grab_set(", caminho.read_text(encoding="utf-8"), caminho.name)

    def test_sem_cores_congeladas_nos_omissos(self):
        # `def f(cor=T.AMBER)` avalia no import e ignora a troca de tema posterior
        problemas = []
        for caminho in _ficheiros():
            if caminho.name == "theme.py":
                continue
            arvore = ast.parse(caminho.read_text(encoding="utf-8"))
            for no in ast.walk(arvore):
                if not isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                omissos = list(no.args.defaults) + [d for d in no.args.kw_defaults if d]
                for omisso in omissos:
                    if "T." in ast.unparse(omisso):
                        problemas.append("%s:%d  def %s(... = %s)" % (
                            caminho.name, no.lineno, no.name, ast.unparse(omisso)))
        self.assertEqual(problemas, [], "resolve a cor dentro da funcao:\n" + "\n".join(problemas))


if __name__ == "__main__":
    unittest.main()