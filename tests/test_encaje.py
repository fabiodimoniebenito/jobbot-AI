from jobbot.domain.cv import CV
from jobbot.domain.encaje import competencias, encaje_rapido


def test_competencias_del_titulo_puntuan_mas_que_las_de_la_descripcion():
    titulo, razones = encaje_rapido({"puesto": "Junior Java Developer", "descripcion": "Equipo de producto."}, CV)
    desc, _ = encaje_rapido({"puesto": "Developer", "descripcion": "Trabajarás con Java."}, CV)
    assert titulo > desc
    assert any("título" in r for r in razones) and "nivel junior" in razones


def test_java_no_casa_con_javascript():
    p, razones = encaje_rapido({"puesto": "JavaScript Developer", "descripcion": ""}, CV)
    assert "ninguna competencia del CV a la vista" in razones


def test_descarte_duro_da_cero():
    assert encaje_rapido({"puesto": "Senior Java Engineer"}, CV) == (0, ["senior/lead"])
    p, razones = encaje_rapido({"puesto": "Camarero/a 20H"}, CV)
    assert p == 0 and "excluido" in razones[0]


def test_adyacentes_sin_verificar_no_cuentan():
    cv = {**CV, "competencias_adyacentes": [{"nombre": "Python", "nivel": "VERIFICAR"}, {"nombre": "Go", "nivel": "básico"}]}
    nombres = competencias(cv)
    assert "Go" in nombres and "Python" not in nombres


def test_rango():
    for o in ({"puesto": "Java Spring Boot PostgreSQL Docker Junior", "descripcion": "Java Maven JUnit Git Angular"},
              {"puesto": "Contable", "descripcion": ""}):
        p, _ = encaje_rapido(o, CV)
        assert 0 <= p <= 100
