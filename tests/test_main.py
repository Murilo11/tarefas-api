import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def client(tmp_path):
    url = f"sqlite:///{tmp_path / 'teste.db'}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    SessionTeste = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = SessionTeste()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_listar_tarefas_quando_vazio_retorna_lista_vazia(client):
    resposta = client.get("/tarefas")

    assert resposta.status_code == 200
    assert resposta.json() == []


def test_health_retorna_ok(client):
    resposta = client.get("/health")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_criar_tarefa_retorna_201_com_id_um_e_nao_concluida(client):
    resposta = client.post("/tarefas", json={"titulo": "estudar pytest"})

    assert resposta.status_code == 201
    assert resposta.json() == {"id": 1, "titulo": "estudar pytest", "concluida": False}


def test_listar_apos_criar_duas_tarefas_retorna_dois_itens(client):
    client.post("/tarefas", json={"titulo": "primeira"})
    client.post("/tarefas", json={"titulo": "segunda"})

    resposta = client.get("/tarefas")

    assert resposta.status_code == 200
    assert len(resposta.json()) == 2
    assert [tarefa["id"] for tarefa in resposta.json()] == [1, 2]


def test_criar_tarefa_com_titulo_vazio_retorna_422(client):
    resposta = client.post("/tarefas", json={"titulo": ""})

    assert resposta.status_code == 422


def test_criar_tarefa_com_titulo_so_espacos_retorna_422(client):
    resposta = client.post("/tarefas", json={"titulo": "   "})

    assert resposta.status_code == 422


def test_criar_tarefa_com_titulo_acima_do_limite_retorna_422(client):
    resposta = client.post("/tarefas", json={"titulo": "a" * 201})

    assert resposta.status_code == 422


def test_criar_tarefa_remove_espacos_das_bordas_do_titulo(client):
    resposta = client.post("/tarefas", json={"titulo": "  estudar  "})

    assert resposta.status_code == 201
    assert resposta.json()["titulo"] == "estudar"


def test_concluir_tarefa_existente_retorna_concluida(client):
    client.post("/tarefas", json={"titulo": "estudar pytest"})

    resposta = client.patch("/tarefas/1/concluir")

    assert resposta.status_code == 200
    assert resposta.json()["concluida"] is True


def test_concluir_tarefa_inexistente_retorna_404(client):
    resposta = client.patch("/tarefas/999/concluir")

    assert resposta.status_code == 404


def test_atualizar_titulo_da_tarefa(client):
    client.post("/tarefas", json={"titulo": "estudar"})

    resposta = client.patch("/tarefas/1", json={"titulo": "estudar pytest"})

    assert resposta.status_code == 200
    assert resposta.json() == {"id": 1, "titulo": "estudar pytest", "concluida": False}


def test_atualizar_titulo_remove_espacos_das_bordas(client):
    client.post("/tarefas", json={"titulo": "estudar"})

    resposta = client.patch("/tarefas/1", json={"titulo": "  revisar  "})

    assert resposta.status_code == 200
    assert resposta.json()["titulo"] == "revisar"


def test_desmarcar_tarefa_concluida(client):
    client.post("/tarefas", json={"titulo": "estudar"})
    client.patch("/tarefas/1/concluir")

    resposta = client.patch("/tarefas/1", json={"concluida": False})

    assert resposta.status_code == 200
    assert resposta.json() == {"id": 1, "titulo": "estudar", "concluida": False}


def test_atualizar_titulo_e_conclusao_juntos(client):
    client.post("/tarefas", json={"titulo": "estudar"})

    resposta = client.patch(
        "/tarefas/1", json={"titulo": "estudar FastAPI", "concluida": True}
    )

    assert resposta.status_code == 200
    assert resposta.json() == {
        "id": 1,
        "titulo": "estudar FastAPI",
        "concluida": True,
    }


def test_atualizar_tarefa_inexistente_retorna_404(client):
    resposta = client.patch("/tarefas/999", json={"titulo": "estudar"})

    assert resposta.status_code == 404


def test_atualizar_tarefa_sem_campos_retorna_422(client):
    client.post("/tarefas", json={"titulo": "estudar"})

    resposta = client.patch("/tarefas/1", json={})

    assert resposta.status_code == 422


@pytest.mark.parametrize(
    "corpo",
    [
        {"titulo": None},
        {"concluida": None},
        {"titulo": ""},
        {"titulo": "   "},
        {"titulo": "a" * 201},
        {"concluida": "talvez"},
    ],
)
def test_atualizar_tarefa_com_corpo_invalido_retorna_422(client, corpo):
    client.post("/tarefas", json={"titulo": "estudar"})

    resposta = client.patch("/tarefas/1", json=corpo)

    assert resposta.status_code == 422
    assert client.get("/tarefas").json() == [
        {"id": 1, "titulo": "estudar", "concluida": False}
    ]


def test_deletar_tarefa_existente_remove_da_listagem(client):
    client.post("/tarefas", json={"titulo": "estudar pytest"})

    resposta = client.delete("/tarefas/1")

    assert resposta.status_code == 204
    assert resposta.content == b""
    assert client.get("/tarefas").json() == []


def test_deletar_tarefa_inexistente_retorna_404(client):
    resposta = client.delete("/tarefas/999")

    assert resposta.status_code == 404


# --- Testes de CORS ---


def test_cors_origem_permitida_retorna_cabecalho(client):
    resposta = client.get("/tarefas", headers={"Origin": "http://localhost:5500"})

    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == "http://localhost:5500"


def test_cors_origem_do_pages_recebe_cabecalho(client):
    resposta = client.get(
        "/tarefas", headers={"Origin": "https://rascunho-tarefas.pages.dev"}
    )

    assert resposta.status_code == 200
    assert (
        resposta.headers["access-control-allow-origin"]
        == "https://rascunho-tarefas.pages.dev"
    )


def test_cors_preflight_com_origem_permitida_retorna_200(client):
    resposta = client.options(
        "/tarefas",
        headers={
            "Origin": "http://localhost:5500",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == "http://localhost:5500"
    assert "POST" in resposta.headers["access-control-allow-methods"]
    cabecalhos_permitidos = resposta.headers["access-control-allow-headers"].lower()
    assert "content-type" in cabecalhos_permitidos


def test_cors_origem_nao_permitida_nao_retorna_cabecalho(client):
    resposta = client.get("/tarefas", headers={"Origin": "https://site-qualquer.com"})

    assert resposta.status_code == 200
    assert "access-control-allow-origin" not in resposta.headers


def test_cabecalhos_de_seguranca_em_resposta_de_sucesso(client):
    resposta = client.get("/tarefas")

    assert resposta.status_code == 200
    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["cross-origin-resource-policy"] == "cross-origin"
    assert resposta.headers["referrer-policy"] == "no-referrer"
    assert resposta.headers["x-frame-options"] == "DENY"


def test_cabecalhos_de_seguranca_em_resposta_de_erro(client):
    resposta = client.patch("/tarefas/999/concluir")

    assert resposta.status_code == 404
    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["cross-origin-resource-policy"] == "cross-origin"
    assert resposta.headers["referrer-policy"] == "no-referrer"
    assert resposta.headers["x-frame-options"] == "DENY"
