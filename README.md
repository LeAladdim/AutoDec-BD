# Mudanças da autodeclaração racial nas candidaturas eleitorais (TSE 2020 e 2024)

**Discente:** Rodrigo Costa Brasil
**Docente:** Sheila Tirony
**Dashboard publicado:** _colar aqui o link do Streamlit Cloud_

Este projeto de Big Data e Analytics mapeia a tendência de mudança na autodeclaração racial de candidatos entre as eleições municipais de 2020 e 2024, usando o estado mais populoso de cada região do país (SP, BA, PR, GO e PA). Além disso, cruza essas mudanças com o gênero das pessoas candidatas.

## 1. Problema, impacto e ODS

Pessoas negras (pretas e pardas) são maioria da população brasileira e as mulheres são mais da metade do eleitorado, mas a presença delas nas candidaturas não acompanha esse peso. Olhar gênero e raça/cor ao mesmo tempo (**interseccionalidade**) mostra desigualdades que cada dimensão sozinha esconde.

Existe ainda um fator que afeta a qualidade dessas estatísticas: candidatos que **mudam a raça/cor declarada** de uma eleição para outra. Isso influencia a leitura dos indicadores e o cumprimento de cotas. A mudança de código não indica irregularidade por si só, mas vale acompanhar.

- **ODS 5:** Igualdade de gênero.
- **ODS 18:** Igualdade étnico-racial (ODS brasileira).
- **Valor gerado:** indicadores abertos para pesquisa, imprensa, partidos e órgãos de controle acompanharem a representação por gênero e raça/cor e a consistência da autodeclaração.

## 2. Arquitetura

```mermaid
flowchart LR
    A[CSVs do TSE<br/>2020 e 2024<br/>5 estados] --> B[ETL em Python<br/>etl/carga.py]
    B -->|limpeza, anonimização,<br/>cruzamento 2020 x 2024| C[(PostgreSQL<br/>Aiven Free Tier)]
    T[Terraform<br/>terraform/] -.provisiona.-> C
    C --> D[Dashboard Streamlit<br/>dashboard/app.py]
    D --> E[Streamlit Community Cloud]
```

```
.
├── terraform/    # Infraestrutura como código (banco PostgreSQL na Aiven)
├── etl/          # carga.py (pipeline) e schema.sql (modelo Estrela)
├── dashboard/    # app.py (Streamlit) e requirements.txt
├── dados/        # CSVs do TSE (não versionados)
├── .env.example  # modelo das variáveis secretas
└── README.md
```

## 3. Conformidade com a LGPD

Os microdados do TSE são públicos, mas trazem dados pessoais. Por isso o pipeline lê só o necessário e anonimiza o que precisa:

| Dado do TSE | Tratamento |
|---|---|
| Nome, CPF, e-mail, data de nascimento | **Nunca lidos.** O ETL usa só as colunas listadas em `COLUNAS` |
| Título de eleitor | Usado só em memória para ligar 2020 a 2024 e convertido em **hash SHA-256 com sal secreto** (16 caracteres). O número original não é gravado |
| Sexo, raça/cor, município, cargo, situação | Mantidos, pois são necessários à análise e não identificam a pessoa sozinhos |

O sal (`SALT`) fica no `.env` e nunca vai para o Git. Sem ele não é possível reconstruir os títulos a partir dos hashes, que servem apenas como IDs anônimos para cruzar as duas eleições.

## 4. Os 5 V's e tipos de dados

- **Volume:** cerca de 213 MB em 10 arquivos CSV (5 estados x 2 eleições). Depois da limpeza ficam cerca de 402 mil candidaturas. Como só 6 colunas são lidas, o banco fica bem abaixo do limite de 1 GB do plano gratuito.
- **Variedade:** dados **estruturados** (tabelas CSV), com campos categóricos (sexo, raça/cor, cargo, situação) e geográficos (UF, município).
- **Velocidade:** carga em **lote**. Os dados são divulgados a cada eleição, sem fluxo contínuo, e o pipeline pode ser reexecutado do zero.
- **Veracidade:** os dados precisam de tratamento: títulos corrompidos por notação científica, duplicatas, códigos de raça/cor fora do padrão (não informado, não divulgável), valores especiais (`#NULO`, `-1`, `-3`) e sexo "NÃO DIVULGÁVEL". O ETL descarta ou normaliza esses casos.
- **Valor:** transforma registros eleitorais em indicadores de representação interseccional e de consistência da autodeclaração, apoiando as ODS 5 e 18.

## 5. Modelo de dados (Estrela)

**Justificativa:** o dashboard faz consultas de agregação (contagens e percentuais por gênero, raça/cor, ano, região e estado). No modelo Estrela, as tabelas fato ficam no centro e as dimensões pequenas ao redor, o que deixa as consultas simples (poucos *joins*) e fáceis de entender. O volume de dados não justifica a normalização extra do modelo Snowflake.

### Dicionário de dados

**`fato_candidatura`** (uma linha por candidato x eleição)

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_anon` | VARCHAR(16) | Hash do título de eleitor (chave anônima do candidato) |
| `ano` | SMALLINT | Ano da eleição (FK `dim_ano`) |
| `uf` | VARCHAR(2) | Estado (FK `dim_uf`) |
| `municipio` | VARCHAR(100) | Município da candidatura |
| `cargo` | VARCHAR(60) | Cargo disputado |
| `sexo` | VARCHAR(30) | Gênero declarado (FK `dim_genero`) |
| `cor_cod` | SMALLINT | Código de raça/cor, de 1 a 5 (FK `dim_cor`) |
| `situacao` | VARCHAR(60) | Situação no turno (eleito, suplente, não eleito...) |
| `eleito` | BOOLEAN | Verdadeiro se a situação começa com "ELEITO" |

**`fato_transicao`** (uma linha por candidato presente em 2020 e 2024)

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_anon` | VARCHAR(16) | Chave anônima do candidato |
| `uf`, `sexo` | | Estado e sexo em 2024 |
| `cor_2020`, `cor_2024` | SMALLINT | Código de raça/cor declarado em cada eleição (FK `dim_cor`) |
| `mudou` | BOOLEAN | Verdadeiro se `cor_2020` for diferente de `cor_2024` |

**Dimensões:** `dim_ano` (ano), `dim_uf` (UF e região), `dim_cor` (códigos 1 a 5: Branca, Preta, Parda, Amarela, Indígena) e `dim_genero` (valores de sexo presentes nos dados).

### Regras de negócio

1. **Anonimização:** o título de eleitor vira hash com sal antes de qualquer gravação.
2. **Escopo de cor/raça:** só os códigos 1 a 5 entram na análise. "Não informado" e "não divulgável" ficam de fora, para não contar como mudança quem apenas passou a declarar.
3. **Deduplicação:** um registro por candidato e eleição (`id_anon` + `ano`).
4. **Candidato recorrente:** quem tem o mesmo `id_anon` em 2020 e 2024.
5. **Mudou de cor:** candidato recorrente cujo código de cor em 2024 é diferente do de 2020.
6. **Eleito:** situação no turno iniciada por "ELEITO" (inclui eleito por QP e por média).
7. **Interseccionalidade:** os indicadores cruzam sexo x raça/cor.
8. **Limitação:** a mudança de cor só existe para quem disputou as duas eleições, por isso o filtro de Ano não se aplica a ela.

## 6. O que o dashboard mostra

- **Filtros (barra lateral):** Ano, Região e Sexo.
- **4 indicadores (KPIs):** total de candidaturas, % de mulheres, % de pessoas pretas e pardas e % de candidatos que mudaram de cor entre 2020 e 2024.
- **Visão geral:** candidaturas por raça/cor e sexo, e por ano e sexo.
- **Mudança de cor:** mapa de calor cor em 2020 x cor em 2024 (a diagonal é quem manteve a cor), as 10 trocas mais frequentes e o percentual de mudança por sexo.
- **Por estado:** candidaturas por UF e sexo, e percentual de mudança por UF.

Nos números atuais, dos cerca de 68,7 mil candidatos que disputaram as duas eleições, cerca de 15,2 mil (22%) declararam uma cor diferente em 2024.

## 7. Guia de reprodução (do zero)

### Pré-requisitos
- Conta gratuita na [Aiven](https://aiven.io) e um **token de API** (Console > User information > Tokens)
- [Terraform](https://developer.hashicorp.com/terraform/install) 1.3 ou superior
- Python 3.10 a 3.13
- Os 10 CSVs do TSE na pasta `dados/` (veja `dados/LEIA-ME.md`)

### Passo 1: clonar e preparar o ambiente
```bash
git clone https://github.com/LeAladdim/AutoDec-BD.git
cd AutoDec-BD
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/Mac: source .venv/bin/activate
pip install -r etl/requirements.txt -r dashboard/requirements.txt
```

### Passo 2: criar o banco com Terraform
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # edite com seu token e o nome do projeto
terraform init
terraform plan
terraform apply
terraform output -raw postgresql_service_uri
cd ..
```
Se o `plan` reclamar do nome do plano ou da nuvem, ajuste `plan` e `cloud_name` em `terraform/variables.tf` conforme o console da Aiven.

### Passo 3: configurar os segredos
```bash
cp .env.example .env
```
No `.env`, cole a URI do passo anterior em `DATABASE_URL` e invente uma frase longa para `SALT`. O `.env` não é versionado.

### Passo 4: rodar o ETL
```bash
python etl/carga.py --dry-run   
python etl/carga.py             
```

### Passo 5: rodar o dashboard localmente
```bash
streamlit run dashboard/app.py
```

### Passo 6: publicar no Streamlit Community Cloud
1. Suba o repositório no GitHub.
2. Em [share.streamlit.io](https://share.streamlit.io), crie um app apontando para `dashboard/app.py`.
3. Em **Advanced settings > Secrets**, cole: `DATABASE_URL = "postgres://..."` (a mesma URI).
4. Copie o link público gerado para o topo deste README.

## 8. Segurança

- Nenhuma senha, token ou chave fica no código. `.env`, `*.tfvars`, `*.tfstate` e `dados/` estão no `.gitignore`.
- O `*.tfstate` guarda a senha do banco.
- Os segredos do deploy ficam nos **Secrets** do Streamlit Cloud.
- Se por algum motivo algo vazar basta eliminar o token e refazer.

## 9. Limitações

- Cobre cinco estados (BA, GO, PA, PR e SP) e duas eleições municipais.
- O cruzamento depende de o título de eleitor ser o mesmo nos dois anos.
- O projeto está rodando com plano gratuito, então precisa ser checado sempre