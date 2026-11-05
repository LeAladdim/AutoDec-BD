"""ETL: CSVs de candidatos do TSE -> PostgreSQL (Aiven), em modelo Estrela.

Uso:
    python etl/carga.py              # processa e carrega no banco (usa o .env)
    python etl/carga.py --dry-run    # só processa e mostra contagens, sem banco

Privacidade (LGPD): o script lê apenas as colunas listadas em COLUNAS. Nome, CPF
e e-mail nunca são lidos. A data de nascimento é lida só para calcular a idade na
data da eleição e é descartada em seguida. O título de eleitor é a chave que
liga 2020 a 2024; ele é convertido em um hash com sal (SALT, do .env) logo na
leitura e descartado. Só o hash e a idade vão para o banco.
"""
import argparse
import hashlib
import os
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
ESTADOS = ["BA", "GO", "PA", "PR", "SP"]
ANOS = (2020, 2024)
REGIAO = {"BA": "Nordeste", "GO": "Centro-Oeste", "PA": "Norte",
          "PR": "Sul", "SP": "Sudeste"}
COR = {1: "Branca", 2: "Preta", 3: "Parda", 4: "Amarela", 5: "Indígena"}

# Coluna do CSV do TSE -> nome interno. Só estas colunas são lidas.
COLUNAS = {
    "NM_UE": "municipio",
    "DS_CARGO": "cargo",
    "DS_GENERO": "sexo",
    "CD_COR_RACA": "cor_cod",
    "DT_NASCIMENTO": "nascimento",   # usada só para calcular a idade; descartada
    "DT_ELEICAO": "data_eleicao",    # idem
    "DS_SIT_TOT_TURNO": "situacao",
    "NR_TITULO_ELEITORAL_CANDIDATO": "titulo",
}
OBRIGATORIAS = ["sexo", "cor_cod", "titulo"]
DATA_ELEICAO = {2020: "2020-11-15", 2024: "2024-10-06"}  # usada se DT_ELEICAO faltar


def ler_csv(caminho: Path) -> pd.DataFrame:
    """Lê o CSV detectando codificação e separador, só com as colunas necessárias."""
    for enc in ("utf-8-sig", "latin1"):
        try:
            with open(caminho, encoding=enc) as f:
                cabecalho = f.readline()
            sep = ";" if cabecalho.count(";") >= cabecalho.count(",") else ","
            return pd.read_csv(caminho, sep=sep, encoding=enc, dtype=str,
                               usecols=lambda c: c in COLUNAS)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Não consegui ler {caminho} (codificação desconhecida).")


def anonimizar(titulo: str, sal: str) -> str:
    return hashlib.sha256((sal + titulo).encode("utf-8")).hexdigest()[:16]


def calcular_idade(nascimento: pd.Series, data_eleicao: pd.Series, ano: int) -> pd.Series:
    """Idade em anos completos na data da eleição. Fora de 16 a 110 vira nulo."""
    nasc = pd.to_datetime(nascimento, format="%d/%m/%Y", errors="coerce")
    ele = pd.to_datetime(data_eleicao, format="%d/%m/%Y", errors="coerce")
    ele = ele.fillna(pd.Timestamp(DATA_ELEICAO[ano]))
    idade = (ele - nasc).dt.days // 365.25
    return idade.where((idade >= 16) & (idade <= 110))


def tratar(df: pd.DataFrame, uf: str, ano: int, sal: str, origem: str) -> pd.DataFrame:
    """Limpeza: nomes, tipos, nulos, duplicatas e anonimização."""
    df = df.rename(columns=COLUNAS)
    for col in COLUNAS.values():
        if col not in df.columns:
            if col in OBRIGATORIAS:
                raise KeyError(f"{origem}: coluna obrigatória ausente ({col}). "
                               "Confira os nomes em COLUNAS no topo do script.")
            print(f"  aviso: {origem} não tem a coluna de '{col}'; ficará vazia.")
            df[col] = None

    n0 = len(df)

    # Título: texto, sem espaços/zeros à esquerda. Notação científica = dígitos perdidos.
    t = df["titulo"].astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    cientifica = t.str.contains(r"[Ee]\+|,", regex=True, na=False)
    if cientifica.any():
        print(f"  aviso: {origem}: {int(cientifica.sum())} títulos em notação "
              "científica foram descartados (dígitos perdidos).")
    t = t.str.lstrip("0")
    valido = t.str.fullmatch(r"\d{6,13}", na=False) & ~cientifica
    df = df.assign(titulo=t)[valido].copy()

    df["sexo"] = df["sexo"].astype("string").str.strip().str.upper()
    df["cor_cod"] = pd.to_numeric(df["cor_cod"], errors="coerce")
    df["idade"] = calcular_idade(df["nascimento"], df["data_eleicao"], ano)
    df = df.drop(columns=["nascimento", "data_eleicao"])  # data de nascimento nunca sai daqui

    # Só os códigos de cor/raça 1 a 5 entram na análise
    df = df[df["cor_cod"].isin(COR.keys()) & df["sexo"].notna()].copy()
    df["cor_cod"] = df["cor_cod"].astype(int)

    df["ano"] = ano
    df["uf"] = uf
    df["municipio"] = df["municipio"].astype("string").str.strip()
    df["cargo"] = df["cargo"].astype("string").str.strip()
    df["situacao"] = df["situacao"].astype("string").str.strip().str.upper()
    df["eleito"] = df["situacao"].fillna("").str.startswith("ELEITO")

    df = df.drop_duplicates("titulo")
    df["id_anon"] = df["titulo"].map(lambda x: anonimizar(x, sal))
    print(f"  {origem}: {n0} linhas lidas -> {len(df)} mantidas")
    return df.drop(columns=["titulo"])  # o título original nunca sai desta função


def montar_tabelas(pasta: Path, sal: str) -> dict:
    partes = []
    for uf in ESTADOS:
        for ano in ANOS:
            arq = pasta / f"consulta_cand_{ano}_{uf}.csv"
            if not arq.exists():
                raise FileNotFoundError(f"Arquivo não encontrado: {arq}")
            print(f"Lendo {arq.name}...")
            partes.append(tratar(ler_csv(arq), uf, ano, sal, arq.name))

    fato = (pd.concat(partes, ignore_index=True)
            .drop_duplicates(["id_anon", "ano"]))
    fato = fato[["id_anon", "ano", "uf", "municipio", "cargo", "sexo",
                 "cor_cod", "idade", "situacao", "eleito"]].copy()
    fato["idade"] = fato["idade"].round().astype("Int64")

    # Transição de cor: quem aparece em 2020 e em 2024 (mesmo hash)
    a20 = (fato[fato["ano"] == 2020][["id_anon", "cor_cod"]]
           .rename(columns={"cor_cod": "cor_2020"}))
    a24 = (fato[fato["ano"] == 2024][["id_anon", "uf", "sexo", "cor_cod"]]
           .rename(columns={"cor_cod": "cor_2024"}))
    trans = a24.merge(a20, on="id_anon", how="inner")
    trans["mudou"] = trans["cor_2020"] != trans["cor_2024"]
    trans = trans[["id_anon", "uf", "sexo", "cor_2020", "cor_2024", "mudou"]]

    return {
        "dim_ano": pd.DataFrame({"ano": list(ANOS)}),
        "dim_uf": pd.DataFrame({"uf": list(REGIAO), "regiao": list(REGIAO.values())}),
        "dim_cor": pd.DataFrame({"cor_cod": list(COR), "cor": list(COR.values())}),
        "dim_genero": pd.DataFrame({"genero": sorted(fato["sexo"].unique())}),
        "fato_candidatura": fato,
        "fato_transicao": trans,
    }


def comandos_ddl() -> list:
    texto = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    sem_comentarios = "\n".join(l for l in texto.splitlines()
                                if not l.strip().startswith("--"))
    return [c.strip() for c in sem_comentarios.split(";") if c.strip()]


def carregar_banco(tabelas: dict, url: str) -> None:
    from sqlalchemy import create_engine  # importado aqui para o --dry-run não exigir

    if url.startswith("postgres://"):  # a Aiven entrega "postgres://"; o SQLAlchemy quer "postgresql://"
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    ordem = ["dim_ano", "dim_uf", "dim_cor", "dim_genero",
             "fato_candidatura", "fato_transicao"]
    with engine.begin() as conn:
        for comando in comandos_ddl():
            conn.exec_driver_sql(comando)
        for nome in ordem:
            print(f"Carregando {nome} ({len(tabelas[nome])} linhas)...")
            tabelas[nome].to_sql(nome, conn, if_exists="append", index=False,
                                 chunksize=2000, method="multi")
    try:
        with engine.connect() as conn:
            tam = conn.exec_driver_sql(
                "SELECT pg_size_pretty(pg_database_size(current_database()))"
            ).scalar()
        print(f"Tamanho do banco: {tam} (limite do plano gratuito: 1 GB)")
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true",
                    help="processa os CSVs e mostra contagens, sem gravar no banco")
    args = ap.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv(RAIZ / ".env")
    except ImportError:
        pass

    sal = os.getenv("SALT")
    if not sal:
        print("Erro: defina SALT no arquivo .env (veja .env.example).")
        return 1
    pasta = Path(os.getenv("DADOS_DIR") or RAIZ / "dados")

    tabelas = montar_tabelas(pasta, sal)
    fato, trans = tabelas["fato_candidatura"], tabelas["fato_transicao"]
    print(f"\nCandidaturas: {len(fato)} | Candidatos nas duas eleições: {len(trans)} "
          f"| Mudaram de cor: {int(trans['mudou'].sum())}")

    if args.dry_run:
        print("--dry-run: nada foi gravado no banco.")
        return 0

    url = os.getenv("DATABASE_URL")
    if not url:
        print("Erro: defina DATABASE_URL no arquivo .env (veja .env.example).")
        return 1
    carregar_banco(tabelas, url)
    print("Carga concluída.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
