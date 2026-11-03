-- Modelo Estrela: 4 dimensões + 2 tabelas fato.
-- Executado pelo etl/carga.py (recria tudo a cada carga).

DROP TABLE IF EXISTS fato_transicao;
DROP TABLE IF EXISTS fato_candidatura;
DROP TABLE IF EXISTS dim_genero;
DROP TABLE IF EXISTS dim_cor;
DROP TABLE IF EXISTS dim_uf;
DROP TABLE IF EXISTS dim_ano;

CREATE TABLE dim_ano (
    ano SMALLINT PRIMARY KEY
);

CREATE TABLE dim_uf (
    uf     VARCHAR(2)  PRIMARY KEY,
    regiao VARCHAR(20) NOT NULL
);

CREATE TABLE dim_cor (
    cor_cod SMALLINT    PRIMARY KEY,
    cor     VARCHAR(20) NOT NULL
);

CREATE TABLE dim_genero (
    genero VARCHAR(30) PRIMARY KEY
);

-- Uma linha por candidatura (candidato x eleição). Sem nenhum dado pessoal:
-- id_anon é um hash com sal do título de eleitor.
CREATE TABLE fato_candidatura (
    id_anon     VARCHAR(16)   NOT NULL,
    ano         SMALLINT      NOT NULL REFERENCES dim_ano (ano),
    uf          VARCHAR(2)    NOT NULL REFERENCES dim_uf (uf),
    municipio   VARCHAR(100),
    cargo       VARCHAR(60),
    sexo        VARCHAR(30)   NOT NULL REFERENCES dim_genero (genero),
    cor_cod     SMALLINT      NOT NULL REFERENCES dim_cor (cor_cod),
    idade       SMALLINT,
    despesa_max NUMERIC(14,2),
    situacao    VARCHAR(60),
    eleito      BOOLEAN       NOT NULL,
    PRIMARY KEY (id_anon, ano)
);

-- Uma linha por candidato presente em 2020 e 2024: cor declarada nas duas eleições.
CREATE TABLE fato_transicao (
    id_anon  VARCHAR(16) PRIMARY KEY,
    uf       VARCHAR(2)  NOT NULL REFERENCES dim_uf (uf),
    sexo     VARCHAR(30) NOT NULL REFERENCES dim_genero (genero),
    cor_2020 SMALLINT    NOT NULL REFERENCES dim_cor (cor_cod),
    cor_2024 SMALLINT    NOT NULL REFERENCES dim_cor (cor_cod),
    mudou    BOOLEAN     NOT NULL
);

CREATE INDEX idx_fc_filtros ON fato_candidatura (ano, uf, sexo, cor_cod);
CREATE INDEX idx_ft_uf      ON fato_transicao (uf, sexo);
