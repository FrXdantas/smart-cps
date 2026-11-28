"""rv. 2.13: guardas cobrem a asserção do SV-COMP (reach_error) e a asserção posta sob condição nova."""
from smart_jbmc.core.repair.loop import _validate_patch

SV = """int X;
void *t(void *a) { X = 1; return 0; }
int main() {
  { if(!(!(!r || !isEmpty()))) { ERROR: {reach_error();abort();} (void)0; } };
  if (X >= 3) {
    ERROR: reach_error();
  }
}
"""

def test_reescrever_condicao_do_reach_error_e_recusado():
    p = SV.replace("!(!(!r || !isEmpty()))", "!(!r || !isEmpty())")
    assert "ALTEROU" in _validate_patch(p, SV, ".c", set(), "assercao")


def test_trocar_o_if_acima_do_reach_error_e_recusado():
    p = SV.replace("if (X >= 3) {", "if (X > 3) {")
    assert "condição nova" in _validate_patch(p, SV, ".c", set(), "assercao")


def test_assert_embrulhado_em_if_e_recusado():
    o = "void __VERIFIER_assert(int cond)\n{\n  assert(cond);\n}\n"
    p = "void __VERIFIER_assert(int cond)\n{\n  if (cond)\n  {\n    assert(cond);\n  }\n}\n"
    assert "condição nova" in _validate_patch(p, o, ".c", set(), "assercao")


def test_com_propriedade_corrida_leitura_atomica_no_reach_error_passa():
    o = "int x;\nvoid f() {\n  x = 0;\n  if (!(x<=0)) ERROR: reach_error();\n}\n"
    p = ("int x;\nvoid f() {\n  __atomic_store_n(&x, 0, 5);\n"
         "  if (!(__atomic_load_n(&x, 5)<=0)) ERROR: reach_error();\n}\n")
    assert _validate_patch(p, o, ".c", set(), "corrida") is None
    assert _validate_patch(p, o, ".c", set(), "assercao") is not None


def test_conserto_com_mutex_passa():
    p = SV.replace("X = 1;", "pthread_mutex_lock(&m); X = 1; pthread_mutex_unlock(&m);")
    assert _validate_patch(p, SV, ".c", set(), "assercao") is None
