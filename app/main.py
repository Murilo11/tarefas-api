from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.models import Tarefa


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(lifespan=lifespan)

# Origens do front-end: local e a URL do site no Cloudflare Pages.
ORIGENS_PERMITIDAS = [
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "https://rascunho-tarefas.pages.dev",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_PERMITIDAS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def adicionar_cabecalhos_de_seguranca(request: Request, call_next):
    resposta = await call_next(request)
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    resposta.headers["Referrer-Policy"] = "no-referrer"
    resposta.headers["X-Frame-Options"] = "DENY"
    return resposta


Titulo = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]


class TarefaEntrada(BaseModel):
    titulo: Titulo


class TarefaAtualizacao(BaseModel):
    titulo: Titulo | None = None
    concluida: bool | None = None

    @model_validator(mode="after")
    def validar_campos(self) -> "TarefaAtualizacao":
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo: titulo ou concluida")
        if "titulo" in self.model_fields_set and self.titulo is None:
            raise ValueError("titulo não pode ser nulo")
        if "concluida" in self.model_fields_set and self.concluida is None:
            raise ValueError("concluida não pode ser nulo")
        return self


class TarefaSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titulo: str
    concluida: bool = False


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/tarefas")
def listar(db: Annotated[Session, Depends(get_db)]) -> list[TarefaSaida]:
    return db.query(Tarefa).all()


@app.post("/tarefas", status_code=201)
def criar(dados: TarefaEntrada, db: Annotated[Session, Depends(get_db)]) -> TarefaSaida:
    tarefa = Tarefa(titulo=dados.titulo)
    db.add(tarefa)
    db.commit()
    db.refresh(tarefa)
    return tarefa


def _atualizar_tarefa(db: Session, tarefa_id: int, campos: dict[str, object]) -> Tarefa:
    resultado = db.execute(
        update(Tarefa).where(Tarefa.id == tarefa_id).values(**campos)
    )
    if resultado.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    db.commit()
    tarefa = db.get(Tarefa, tarefa_id)
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    return tarefa


@app.patch("/tarefas/{tarefa_id}")
def atualizar(
    tarefa_id: int,
    dados: TarefaAtualizacao,
    db: Annotated[Session, Depends(get_db)],
) -> TarefaSaida:
    return _atualizar_tarefa(db, tarefa_id, dados.model_dump(exclude_unset=True))


@app.patch("/tarefas/{tarefa_id}/concluir", deprecated=True)
def concluir(tarefa_id: int, db: Annotated[Session, Depends(get_db)]) -> TarefaSaida:
    return _atualizar_tarefa(db, tarefa_id, {"concluida": True})


@app.delete("/tarefas/{tarefa_id}", status_code=204)
def deletar(tarefa_id: int, db: Annotated[Session, Depends(get_db)]) -> None:
    resultado = db.execute(delete(Tarefa).where(Tarefa.id == tarefa_id))
    if resultado.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    db.commit()
