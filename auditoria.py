#!/usr/bin/env python3
"""Recalcula as métricas do CAEST com pandas e verifica os cartões do Radar no navegador."""

import argparse
import csv
import hashlib
import io
import json
import platform
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from importlib import metadata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
CAEST = "caest.unemat.aia.roo"
TITLES = {
    "views": "Views",
    "reach": "Reach",
    "interactions": "Content interactions",
    "visits": "Instagram profile visits",
    "clicks": "Instagram link clicks",
    "follows": "Instagram follows",
}
DAILY = list(TITLES)
REQUIRED = set(DAILY) | {"posts", "audience", "formats"}
COMPONENTS = ["Likes", "Shares", "Comments", "Saves"]
COUNTS = ["Views", "Reach", *COMPONENTS, "Follows"]
POST_COLUMNS = ["Post ID", "Account username", "Publish time", "Post type", *COUNTS]
# A chave inclui a seção. Há dois cartões chamados Visualizações.
CARDS = {
    "postKpis": [
        "Publicações",
        "Visualizações",
        "Alcance somado",
        "Interações calculadas",
        "Engajamento ponderado",
        "Compartilhamentos",
        "Salvamentos",
        "Maior intervalo",
    ],
    "dailyKpis": [
        "Visualizações",
        "Alcance diário somado",
        "Interações",
        "Visitas ao perfil",
        "Cliques em links",
        "Follows registrados",
    ],
    "audienceKpis": ["Seguidores"],
}
LABELS = [(section, label) for section, labels in CARDS.items() for label in labels]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_csv(folder, name, rows, columns=None):
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows, columns=columns)
    df.to_csv(
        folder / (name + ".csv"),
        sep=";",
        encoding="utf-8-sig",
        index=False,
        decimal=",",
        date_format="%Y-%m-%d",
        na_rep="",
        lineterminator="\n",
    )


def save_json(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def read_rows(data):
    """O leitor CSV preserva legendas multilinha e IDs sem conversão para float."""
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    text = data.decode(encoding)
    directive = re.match(r"(?i)^sep=(.)\r?\n", text)
    sep = directive[1] if directive else ","
    if directive:
        text = text[directive.end() :]
    elif (
        text.splitlines()
        and ";" in text.splitlines()[0]
        and "," not in text.splitlines()[0]
    ):
        sep = ";"
    rows = [
        [v.strip() for v in row]
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=sep, strict=True)
        if any(v.strip() for v in row)
    ]
    if not rows:
        raise ValueError("arquivo vazio")
    return rows, encoding, sep


def identify(rows):
    for i, fields in enumerate(rows[:25]):
        if "Post ID" in fields or "Publish time" in fields:
            return "posts", i
        if "Stories" in fields and "Posts" in fields:
            return "formats", i
        if fields[:2] == ["Date", "Primary"]:
            title = " ".join(" ".join(row) for row in rows[:i]).casefold()
            matches = [
                k for k, title_csv in TITLES.items() if title_csv.casefold() in title
            ]
            if len(matches) == 1:
                return matches[0], i
            raise ValueError("título da série Date/Primary ausente ou ambíguo")
        if fields[0] == "IG_ACCOUNT,FOLLOW,UNIQUE_USERS":
            return "audience", i
    raise ValueError("estrutura desconhecida. Use os CSVs originais em inglês.")


def frame(header, rows, required):
    missing = set(required) - set(header)
    if missing:
        raise ValueError("faltam colunas " + ", ".join(sorted(missing)))
    if len(set(header)) != len(header) or "" in header:
        raise ValueError("cabeçalho repetido ou em branco")
    if not rows:
        raise ValueError("seção sem registros")
    for i, row in enumerate(rows, 1):
        if len(row) != len(header):
            raise ValueError(
                f"registro {i} com {len(row)} campos. Esperados {len(header)}."
            )
    return pd.DataFrame(rows, columns=header, dtype="string").replace("", pd.NA)


def parse_date(values, daily=False):
    formats = (
        ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"]
        if daily
        else [
            "%m/%d/%Y %H:%M",
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d",
        ]
    )
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    for fmt in formats:
        result = result.fillna(pd.to_datetime(values, format=fmt, errors="coerce"))
    return result.dt.normalize()


def daily_series(table, key):
    valid = table.dropna(subset=["dia", "Primary"])
    if valid.empty:
        raise ValueError(f"{key} sem pares válidos de data e valor")
    return (
        valid.drop_duplicates("dia", keep="last")
        .set_index("dia")["Primary"]
        .rename(key)
    )


class Audit:
    def __init__(self):
        self.inventory = []
        self.fields = []
        self.events = []
        self.files = {}
        self.tables = {}

    def flag(self, section, field, raw, mask, reason):
        for idx in raw.index[mask.fillna(False)]:
            self.events.append(
                [
                    section,
                    int(idx) + 1,
                    field,
                    reason,
                    "" if pd.isna(raw[idx]) else str(raw[idx]),
                ]
            )

    def inspect(self, section, table, numbers=(), key=None, date=None, percent=False):
        """A inspeção precede a limpeza. Os índices são ordinais dentro de cada seção."""
        original = table.copy()
        self.flag(
            section,
            "*",
            pd.Series("linha", index=table.index),
            original.duplicated(),
            "linha repetida",
        )
        for name in original:
            raw = original[name]
            self.flag(section, name, raw, raw.isna(), "ausente")
            kind = "texto"
            invalid = negative = 0
            if name in numbers:
                kind = "percentual" if percent else "contagem"
                clean = raw.str.removesuffix("%") if percent else raw.copy()
                if not percent:
                    grouped = clean.str.fullmatch(r"\d{1,3}([.,]\d{3})+").fillna(False)
                    clean.loc[grouped] = clean[grouped].str.replace(
                        r"[.,]", "", regex=True
                    )
                values = pd.to_numeric(
                    clean.str.replace(",", ".", regex=False), errors="coerce"
                )
                neg = values.lt(0).fillna(False)
                bad = raw.notna() & (
                    values.isna() | values.isin([float("inf"), -float("inf")])
                )
                if percent:
                    bad |= values.gt(100).fillna(False)
                else:
                    bad |= values.mod(1).ne(0).fillna(False) | values.gt(
                        2**53 - 1
                    ).fillna(False)
                negative, invalid = int(neg.sum()), int(bad.sum())
                self.flag(section, name, raw, neg, "negativo")
                self.flag(section, name, raw, bad, "número inválido")
                table[name] = values.mask(neg | bad).astype(
                    "Float64" if percent else "Int64"
                )
            if name == date:
                kind = "data"
                converted = parse_date(raw, section in DAILY)
                bad = raw.notna() & converted.isna()
                invalid = int(bad.sum())
                self.flag(section, name, raw, bad, "data inválida")
                table["dia"] = converted
            self.fields.append(
                [
                    section,
                    name,
                    kind,
                    len(raw),
                    int(raw.isna().sum()),
                    int(raw.nunique()),
                    invalid,
                    negative,
                ]
            )
        if key:
            keys = table[key]
            self.flag(
                section, key, keys, keys.notna() & keys.duplicated(), "chave repetida"
            )
        return table

    def read_audience(self, rows):
        # Cada bloco tem seu próprio cabeçalho e sua própria chave.
        headings = {
            "seguidores": ["IG_ACCOUNT,FOLLOW,UNIQUE_USERS"],
            "idades": ["Age", "Women", "Men"],
            "cidades": ["Top cities", "Value"],
            "paises": ["Top countries", "Value"],
        }
        result = {}
        for section, header in headings.items():
            if rows.count(header) != 1:
                raise ValueError(f"seção {section} ausente ou repetida")
            start = rows.index(header) + 1
            block = []
            for row in rows[start:]:
                if row[0].startswith("Instagram followers by "):
                    break
                block.append(row)
            if section == "seguidores":
                if len(block) != 1:
                    raise ValueError("esperado um total de seguidores")
                result[section] = self.inspect(
                    section, frame(["total"], block, []), ["total"]
                )
            else:
                table = frame(header, block, header)
                result[section] = self.inspect(
                    section, table, header[1:], header[0], percent=True
                )
        return result

    def load(self, folder, out):
        errors = []
        paths = sorted(
            p
            for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
        for path in paths:
            data = path.read_bytes()
            info = {
                "arquivo": path.name,
                "bytes": len(data),
                "sha256": digest(data),
                "modificado_utc": datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc
                ).isoformat(),
            }
            self.inventory.append(info)
            try:
                rows, encoding, sep = read_rows(data)
                kind, idx = identify(rows)
                header, body = rows[idx], rows[idx + 1 :]
                info.update(
                    tipo=kind,
                    codificacao=encoding,
                    separador=sep,
                    cabecalho=" | ".join(header),
                    linhas_logicas=len(rows),
                )
                if kind in self.files:
                    raise ValueError(
                        f"relatório {kind} já presente em {self.files[kind].name}"
                    )
                if kind == "audience":
                    blocks = self.read_audience(rows)
                    self.tables.update(blocks)
                    info.update(
                        registros=sum(map(len, blocks.values())),
                        cabecalho=" | ".join(blocks),
                    )
                else:
                    if kind in DAILY:
                        df = frame(header, body, ["Date", "Primary"])
                        self.inspect(kind, df, ["Primary"], "dia", "Date")
                    elif kind == "formats":
                        df = frame(header, body, ["Stories", "Posts"])
                        self.inspect(kind, df, ["Stories", "Posts"])
                        if len(df) != 1:
                            raise ValueError("esperada uma linha no resumo de formatos")
                    else:
                        df = frame(header, body, POST_COLUMNS)
                        numeric = COUNTS + (
                            ["Duration (sec)"] if "Duration (sec)" in df else []
                        )
                        self.inspect(kind, df, numeric, "Post ID", "Publish time")
                        if (
                            "Date" in df
                            and not df["Date"].fillna("").eq("Lifetime").all()
                        ):
                            raise ValueError(
                                "confira a coluna Date das publicações. Esperado Lifetime."
                            )
                    info["registros"] = len(df)
                    if "dia" in df:
                        dates = df["dia"].dropna()
                        if len(dates):
                            info.update(
                                inicio=dates.min().date(),
                                fim=dates.max().date(),
                                dias_distintos=dates.nunique(),
                            )
                    self.tables[kind] = df
                self.files[kind] = path
            except (ValueError, csv.Error, OverflowError, TypeError) as exc:
                info["erro"] = str(exc)
                errors.append(f"{path.name} — {exc}")
        missing = REQUIRED - self.files.keys()
        if missing:
            errors.append("Faltam relatórios válidos de " + ", ".join(sorted(missing)))
        save_csv(out, "inventario", self.inventory)
        save_csv(
            out,
            "estrutura",
            self.fields,
            [
                "secao",
                "campo",
                "tipo",
                "linhas",
                "ausentes",
                "distintos_brutos",
                "invalidos",
                "negativos",
            ],
        )
        save_csv(
            out,
            "ocorrencias",
            self.events,
            ["secao", "registro", "campo", "ocorrencia", "valor"],
        )
        if errors:
            raise ValueError("\n".join(errors))

    def prepare(self, out):
        vectors = [daily_series(self.tables[k], k) for k in DAILY]
        observed = pd.concat(vectors, axis=1).sort_index()
        calendar = pd.date_range(observed.index.min(), observed.index.max(), name="dia")
        daily = observed.reindex(calendar)
        coverage = []
        for k in DAILY:
            s = daily[k].dropna()
            internal = daily.loc[s.index.min() : s.index.max(), k]
            coverage.append(
                [
                    k,
                    s.index.min(),
                    s.index.max(),
                    len(s),
                    len(internal),
                    int(internal.isna().sum()),
                    int(daily[k].isna().sum()),
                    int(s.eq(0).sum()),
                ]
            )
        save_csv(
            out,
            "cobertura",
            coverage,
            [
                "metrica",
                "primeiro_valido",
                "ultimo_valido",
                "dias_validos",
                "dias_entre_extremos",
                "lacunas_internas",
                "ausentes_calendario",
                "zeros",
            ],
        )
        gaps = (
            daily.isna()
            .rename_axis("data")
            .reset_index()
            .melt("data", var_name="metrica")
        )
        save_csv(out, "lacunas", gaps.loc[gaps.value, ["data", "metrica"]])
        posts = self.tables["posts"].copy()
        posts["registro"] = posts.index + 1
        if "Permalink" not in posts:
            posts["Permalink"] = pd.NA
        if "Description" not in posts:
            posts["Description"] = pd.NA
        posts = posts.dropna(
            how="all", subset=["Post ID", "Publish time", "Description"]
        )
        posts["chave"] = (
            posts["Post ID"]
            .fillna(posts["Permalink"])
            .fillna("linha-" + posts["registro"].astype(str))
        )
        posts["Account username"] = posts["Account username"].fillna(
            "Perfil não informado"
        )
        posts = posts.drop_duplicates("chave", keep="last").sort_index()
        posts["formato"] = posts["Post type"].replace(
            {
                "IG reel": "Reels",
                "IG carousel": "Carrossel",
                "IG image": "Imagem única",
                "IG story": "Stories",
            }
        )
        return calc_posts(posts), daily


def calc_posts(posts):
    posts = posts.copy()
    posts["interacoes"] = posts[COMPONENTS].sum(axis=1, min_count=4)
    eligible = posts["Reach"].gt(0).fillna(False) & posts["interacoes"].notna()
    posts["elegivel"] = eligible
    posts["numerador"] = posts["interacoes"].where(eligible)
    posts["denominador"] = posts["Reach"].where(eligible)
    posts["taxa_pct"] = 100 * posts["numerador"] / posts["denominador"]
    return posts


def total(s):
    value = s.sum(min_count=1)
    return None if pd.isna(value) else int(value)


def ratio(posts):
    num, den = total(posts["numerador"]), total(posts["denominador"])
    return Decimal(100 * num) / Decimal(den) if den else None


def subset(posts, daily, account, start, end):
    if account:
        posts = posts[posts["Account username"] == account]
    if start:
        posts = posts[posts["dia"] >= start]
        daily = daily.loc[start:]
    if end:
        posts = posts[posts["dia"] <= end]
        daily = daily.loc[:end]
    return posts, daily


def calculate(posts, daily, followers):
    gaps = posts["dia"].dropna().drop_duplicates().sort_values().diff().dt.days.dropna()
    return [
        len(posts),
        total(posts.Views),
        total(posts.Reach),
        total(posts.interacoes),
        ratio(posts),
        total(posts.Shares),
        total(posts.Saves),
        int(gaps.max()) if len(gaps) else None,
        *[total(daily[k]) for k in DAILY],
        followers,
    ]


def aggregates(posts, daily, tables, out):
    cols = [
        "registro",
        "Post ID",
        "Account username",
        "dia",
        "formato",
        *COUNTS,
        "interacoes",
        "elegivel",
        "numerador",
        "denominador",
        "taxa_pct",
        "Permalink",
    ]
    save_csv(out, "publicacoes", posts[cols])
    save_csv(out, "serie_diaria", daily.rename_axis("dia").reset_index())
    month = daily.groupby(daily.index.strftime("%Y-%m")).sum(min_count=1)
    obs = daily.groupby(daily.index.strftime("%Y-%m")).count().add_prefix("dias_")
    counts = (
        posts.groupby(posts.dia.dt.strftime("%Y-%m")).size().rename("posts_publicados")
    )
    monthly = pd.concat([month, obs, counts], axis=1).sort_index()
    monthly["posts_publicados"] = monthly["posts_publicados"].fillna(0).astype(int)
    save_csv(out, "mensal", monthly.rename_axis("mes").reset_index())
    for key in ["idades", "cidades", "paises", "formats"]:
        save_csv(out, key, tables[key])
    formats = []
    for fmt, g in posts.groupby("formato", dropna=False, sort=False):
        formats.append(
            [
                fmt,
                len(g),
                g.Views.dropna().median() if g.Views.notna().any() else None,
                g.Reach.dropna().median() if g.Reach.notna().any() else None,
                total(g.interacoes),
                int(g.elegivel.sum()),
                float(ratio(g)) if ratio(g) is not None else None,
            ]
        )
    save_csv(
        out,
        "por_formato",
        formats,
        [
            "formato",
            "n",
            "mediana_views",
            "mediana_alcance",
            "interacoes",
            "elegiveis",
            "taxa_pct",
        ],
    )
    peak_rows = []
    for key in DAILY:
        series = daily[key].dropna()
        if len(series):
            for day in series.index[series == series.max()]:
                peak_rows.append([key, day, int(series.max())])
    save_csv(out, "picos", peak_rows, ["metrica", "dia", "valor"])


def display_value(value, rate=False):
    if value is None:
        return "—"
    if rate:
        return (
            str(
                Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            ).replace(".", ",")
            + "%"
        )
    return format(int(value), ",").replace(",", ".")


def read_number(text):
    s = re.sub(r"\s+", "", text).removesuffix("dias").removesuffix("%")
    if s == "—":
        return None
    if not re.fullmatch(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?", s):
        raise ValueError(f"número do painel não reconhecido {text!r}")
    return Decimal(s.replace(".", "").replace(",", "."))


def compare(values, captured):
    rows = []
    for (section, label), value in zip(LABELS, values, strict=True):
        rate = label == "Engajamento ponderado"
        expected = display_value(value, rate)
        raw = captured.get(section, {}).get(label)
        status, delta = "PENDENTE", None
        if raw is not None:
            try:
                observed = read_number(raw)
                target = read_number(expected)
                if observed is not None and value is not None:
                    delta = str(observed - Decimal(value))
                if observed != target:
                    status = "DIVERGE"
                elif observed is None:
                    status = "AMBOS SEM VALOR"
                elif rate and not raw.strip().endswith("%"):
                    status = "DIVERGE"
                else:
                    status = "CONFERE"
            except ValueError:
                status = "ILEGÍVEL"
        rows.append(
            {
                "secao": section,
                "indicador": label,
                "python": str(value) if value is not None else "",
                "python_exibido": expected,
                "painel": raw,
                "diferenca_painel_menos_bruto": delta,
                "resultado": status,
            }
        )
    return rows


def matches(rows):
    return all(r["resultado"] in ("CONFERE", "AMBOS SEM VALOR") for r in rows)


def extract(page):
    """Lê apenas os rótulos e números renderizados. Não chama as funções de cálculo do HTML."""
    result = {}
    for section in CARDS:
        pairs = page.locator("#" + section + " .kpi").evaluate_all(
            """cards => cards.map(c => [c.querySelector('.label').textContent.trim(),
                                       c.querySelector('.value').textContent.trim()])"""
        )
        if len(dict(pairs)) != len(pairs):
            raise ValueError(f"cartão repetido em {section}")
        result[section] = dict(pairs)
    return result


def upload(page, files):
    """Aciona o input real. Espera uma nova escrita no status mesmo em reimportações iguais."""
    page.evaluate("""() => {
        const node = document.querySelector('#status');
        window.auditReady = false;
        const waiter = new MutationObserver(() => {window.auditReady = true; waiter.disconnect()});
        waiter.observe(node,{childList:true,characterData:true,subtree:true});
    }""")
    page.set_input_files("#file", files)
    page.wait_for_function("window.auditReady", timeout=30000)
    status = page.locator("#status").text_content()
    if "Erro em " in status or len(status.splitlines()) < len(files):
        raise ValueError("importação rejeitada pelo HTML — " + status)
    return status


def filters(page, account, start=None, end=None):
    page.select_option("#account", value=account)
    for selector, value in [("#from", start), ("#to", end)]:
        page.fill(selector, value or "")
        page.dispatch_event(selector, "change")
    actual = [page.input_value(k) for k in ("#account", "#from", "#to")]
    if actual != [account, start or "", end or ""]:
        raise ValueError("o painel não manteve os filtros solicitados")


def fake_file(name, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerows(rows)
    return {
        "name": name,
        "mimeType": "text/csv",
        "buffer": buffer.getvalue().encode("utf-8-sig"),
    }


def functional_tests(
    page,
    files,
    posts,
    daily,
    followers,
    tables,
    captured,
    selected_values,
    account,
    start,
    end,
    status,
    out,
):
    """Casos 9–11 usam exemplos controlados em memória. Os arquivos de entrada são somente lidos."""
    results, evidence = [], {}

    def record(title, ok, detail):
        results.append([len(results) + 1, title, "PASSOU" if ok else "FALHOU", detail])

    def check_filter(name, profile, first, last):
        filters(page, profile, first, last)
        expected = calculate(*subset(posts, daily, profile, first, last), followers)
        rows = compare(expected, extract(page))
        evidence[name] = rows
        record(
            name,
            matches(rows),
            f"Perfil {profile or 'todos'}, {first or 'início'} até {last or 'fim'}. "
            f"{expected[0]} publicações. "
            + ", ".join(r["indicador"] for r in rows if r["resultado"] == "DIVERGE"),
        )

    # 1. Cada nome deve aparecer na resposta do importador. Verifica ainda o resumo sem filtro.
    extra = page.locator("#extraFormats").text_content()
    summary = tables["formats"].iloc[0]
    ok = all(p.name in status for p in files.values())
    for key in ("Stories", "Posts"):
        ok &= (
            pd.notna(summary[key]) and key + " " + display_value(summary[key]) in extra
        )
    for field, label in [("Women", "Mulheres"), ("Men", "Homens")]:
        val = tables["idades"][field].sum(min_count=1)
        expected = display_value(None if pd.isna(val) else Decimal(str(val)), True)
        ok &= captured["audienceKpis"].get(label) == expected
    record("Importar nove relatórios, formatos e audiência", ok, extra)
    # 2–5. Recorte principal, todos os perfis, limites inclusivos e recorte vazio.
    primary = compare(selected_values, captured)
    record(
        "Conferir os 15 cartões no recorte solicitado",
        matches(primary),
        f"{sum(r['resultado'] == 'CONFERE' for r in primary)} concordâncias numéricas",
    )
    check_filter("Todos os perfis e período integral", "", None, None)
    sample = posts if not account else posts.loc[posts["Account username"] == account]
    dates = sample.dia.dropna()
    day = (dates.value_counts().idxmax() if len(dates) else daily.index.min()).strftime(
        "%Y-%m-%d"
    )
    check_filter("Incluir as duas extremidades no mesmo dia", account, day, day)
    outside = (max(daily.index.max(), posts.dia.max()) + pd.Timedelta(days=1)).strftime(
        "%Y-%m-%d"
    )
    check_filter("Período sem registros", account, outside, outside)
    # 6. O ranking vem de uma tabela do painel, com ordenação estável em empates.
    filters(page, account)
    page.select_option("#rankingMetric", "shares")
    ranking = page.locator("#ranking tbody tr").evaluate_all(
        """rows=>rows.map(r=>[r.cells[0].textContent, r.cells[3].textContent])"""
    )
    top = (
        sample.dropna(subset=["Shares"])
        .sort_values("Shares", ascending=False, kind="stable")
        .head(10)
    )
    expected = [
        [d.strftime("%Y-%m-%d") if pd.notna(d) else "", display_value(v)]
        for d, v in zip(top.dia, top.Shares)
    ]
    evidence["ranking"] = {"html": ranking, "python": expected}
    record(
        "Ordenar por compartilhamentos",
        ranking == expected and bool(expected),
        f"{len(ranking)} linhas comparadas por data e valor",
    )
    # 7. O denominador do cartão é a união das datas observadas, não o calendário preenchido.
    captions = page.locator("#dailyKpis .kpi").evaluate_all(
        """cards => Object.fromEntries(cards.map(c=>[c.querySelector('.label').textContent,
                                                  c.querySelector('small').textContent]))"""
    )
    observed = len(daily.dropna(how="all"))
    expected_cov = f"{daily.follows.count()}/{observed} datas com dados"
    record(
        "Preservar a cobertura parcial de follows",
        captions.get("Follows registrados") == expected_cov,
        str(captions.get("Follows registrados")),
    )
    # 8. Uma segunda carga da série não pode dobrar a contagem ou apagar outra coluna.
    before = extract(page)
    upload(page, [str(files["views"])])
    after_account = page.input_value("#account")
    filters(page, account)
    after = extract(page)
    evidence["reimportacao"] = {
        "perfil_inicial": account,
        "perfil_automatico": after_account,
        "antes": before,
        "depois_com_mesmo_filtro": after,
    }
    detail = "Cartões comparados sob o mesmo filtro."
    if after_account != account:
        detail += f" O painel selecionou {after_account or 'todos'} ao importar. Filtro original reaplicado."
    record("Reimportar Views sem acumular valores", before == after, detail)
    # 9–10. Os números controlados diferenciam soma de interações e numerador elegível.
    header = ["Post ID", "Account username", "Publish time", "Post type", *COUNTS]

    def example(i, reach, likes):
        return [
            str(i),
            "controle",
            "04/23/2026 06:30",
            "IG reel",
            200,
            reach,
            likes,
            2,
            1,
            1,
            0,
        ]

    def controlled(rows, name, checks):
        upload(page, [fake_file("controle.csv", [header, *rows])])
        filters(page, "controle")
        values = extract(page)["postKpis"]
        test_data = frame(header, [[str(v) for v in row] for row in rows], POST_COLUMNS)
        Audit().inspect("posts", test_data, COUNTS, "Post ID", "Publish time")
        computed = calculate(calc_posts(test_data), daily, followers)
        python_values = {
            label: display_value(value, label == "Engajamento ponderado")
            for label, value in zip(CARDS["postKpis"], computed)
            if label in checks
        }
        evidence[name] = {
            "linhas": rows,
            "colunas": header,
            "esperado": checks,
            "html": values,
            "python": python_values,
        }
        ok = python_values == checks and all(
            values.get(k) == v for k, v in checks.items()
        )
        record(name, ok, str(checks))

    controlled(
        [example(1, 100, 6), example(2, 0, 26), example(3, "", 16)],
        "Excluir alcance zero ou ausente da taxa",
        {
            "Interações calculadas": "60",
            "Alcance somado": "100",
            "Engajamento ponderado": "10,0%",
        },
    )
    controlled(
        [example(1, 100, 6), example(2, 300, "")],
        "Excluir interação incompleta das duas somas da taxa",
        {
            "Interações calculadas": "10",
            "Alcance somado": "400",
            "Engajamento ponderado": "10,0%",
        },
    )
    # 11. Duplicata, valor negativo e data inválida em uma série artificial.
    series = [
        ["Views"],
        ["Date", "Primary"],
        ["2026-04-01", "3"],
        ["2026-04-01", "7"],
        ["2026-04-02", "-5"],
        ["2026-02-30", "300"],
    ]
    upload(page, [fake_file("Views.csv", series)])
    v = extract(page)["dailyKpis"]["Visualizações"]
    control = Audit()
    df = frame(series[1], series[2:], ["Date", "Primary"])
    control.inspect("views", df, ["Primary"], "dia", "Date")
    computed = total(daily_series(df, "views"))
    errors = {row[3] for row in control.events}
    ok = (
        v == "7"
        and computed == 7
        and errors == {"data inválida", "negativo", "chave repetida"}
    )
    evidence["serie_controle"] = {
        "dados": series,
        "html": v,
        "python": computed,
        "alertas": control.events,
    }
    record(
        "Manter última data válida e rejeitar negativos e data impossível",
        ok,
        f"Esperado 7, Python {computed}, HTML {v}",
    )
    # 12. Aciona a limpeza e recarrega o lote original.
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#reset").click()
    cleared = extract(page)
    empty = (
        cleared["postKpis"].get("Publicações") == "—"
        and not cleared["audienceKpis"]
        and all(x == "—" for x in cleared["dailyKpis"].values())
    )
    upload(page, [str(p) for p in files.values()])
    filters(page, account, start, end)
    record(
        "Limpar e restaurar os originais",
        empty and extract(page) == captured,
        "Restauração do recorte inicial",
    )
    save_json(out / "evidencias_testes.json", evidence)
    save_csv(out, "testes", results, ["caso", "acao", "resultado", "evidencia"])
    return results


def run_browser(args, audit, posts, daily, followers, values, out, manifest):
    from playwright.sync_api import sync_playwright

    html = args.painel.resolve()
    manifest["painel"] = html.name
    manifest["sha256_html"] = digest(html.read_bytes())
    with sync_playwright() as pw:
        options = {"channel": "chrome"} if args.chrome else {}
        browser = pw.chromium.launch(**options)
        manifest["navegador"] = browser.version
        page = browser.new_page(locale="pt-BR", timezone_id="America/Cuiaba")
        page.set_default_timeout(10000)
        page.route(
            "**/*",
            lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort(),
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(html.as_uri())
        status = upload(page, [str(p) for p in audit.files.values()])
        filters(page, args.conta, args.inicio, args.fim)
        captured = extract(page)
        save_json(
            out / "captura_painel.json",
            {
                "arquivo": html.name,
                "sha256": manifest["sha256_html"],
                "status": status,
                "filtros": manifest["filtros"],
                "cartoes": captured,
            },
        )
        rows = compare(values, captured)
        write_comparison(out, rows)
        tests = functional_tests(
            page,
            audit.files,
            posts,
            daily,
            followers,
            audit.tables,
            captured,
            values,
            args.conta,
            args.inicio,
            args.fim,
            status,
            out,
        )
        browser.close()
        if errors:
            raise ValueError("erro JavaScript no painel — " + " | ".join(errors[:3]))
    return rows, tests


def write_comparison(out, rows):
    save_csv(out, "comparacao", rows)
    table = pd.DataFrame(rows)[
        ["secao", "indicador", "python_exibido", "painel", "resultado"]
    ]
    for row in table.fillna("—").itertuples(index=False, name=None):
        print(f"{row[0]:13} {row[1]:25} {row[2]:>10} {row[3]:>10}  {row[4]}")


def render_report(out, rows, tests, manifest, p, d, audit):
    def table(cols, data):
        header = "".join(f"<th>{escape(str(c))}</th>" for c in cols)
        body = "".join(
            "<tr>"
            + "".join(
                f"<td>{escape(str(v if v is not None else '—'))}</td>" for v in row
            )
            + "</tr>"
            for row in data
        )
        return f"<div><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>"

    compared = sum(r["resultado"] == "CONFERE" for r in rows)
    passed = sum(test[2] == "PASSOU" for test in tests)
    f = manifest["filtros"]
    description = f"{f['conta'] or 'Todos os perfis'} · {f['inicio'] or 'Início da base'} até {f['fim'] or 'fim da base'}"
    tables = table(
        ["Base", "Indicador", "Python", "Painel", "Resultado"],
        [
            [
                {
                    "postKpis": "Publicações",
                    "dailyKpis": "Série diária",
                    "audienceKpis": "Audiência",
                }[r["secao"]],
                r["indicador"],
                r["python_exibido"],
                r["painel"],
                r["resultado"],
            ]
            for r in rows
        ],
    )
    rate = ratio(p)
    equation = (
        f"{total(p.numerador)} ÷ {total(p.denominador)} × 100 = {rate:.6f}%".replace(
            ".", ","
        )
        if rate is not None
        else "Sem publicações elegíveis para a taxa"
    )
    info = manifest["versoes"]
    issues = [e for e in audit.events if e[3] != "ausente"]
    monthly = d.groupby(d.index.strftime("%Y-%m")).sum(min_count=1)
    months = table(
        [
            "Mês",
            "Views",
            "Alcance somado",
            "Interações",
            "Visitas",
            "Cliques",
            "Follows",
        ],
        [
            [idx, *[display_value(None if pd.isna(x) else x) for x in row]]
            for idx, row in monthly.iterrows()
        ],
    )
    tests_html = (
        table(["Caso", "Teste funcional", "Resultado", "Evidência"], tests)
        if tests
        else "Testes pendentes."
    )
    html = f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>CAEST • Conferência</title>
<style>body{{margin:3% auto;padding:0 22px;max-width:1040px;color:#112c43;font:16px/1.5 "DejaVu Sans","Helvetica Neue",Arial,sans-serif}}
h1{{letter-spacing:-1px;line-height:1.2}}h2{{margin:28px 0 8px;font-size:21px}}
div{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}tr{{break-inside:avoid}}
td,th{{text-align:left;padding:8px;border-bottom:1px solid #d4dfe6}}th{{background:#e4f3f3}}
strong{{color:#00665d}}article{{padding:18px;background:#f1f5fb;border-left:4px solid #087e76}}
small{{overflow-wrap:anywhere}}@media print{{body{{margin:0;padding:0}}div{{overflow:visible}}th,td{{font-size:10pt}}}}</style>
<strong>CAEST &nbsp; / &nbsp; UNEMAT</strong>
<h1>Conferência do Instagram</h1><p>{escape(description)}</p>
<article><b>{compared} de 15 concordâncias numéricas · {passed} de 12 testes aprovados</b>
<br>{escape(equation)} · {int(p.elegivel.sum())} de {len(p)} posts elegíveis para a taxa ponderada.</article>
<h2>Recálculo independente e cartões do painel</h2>{tables}
<p>O perfil selecionado filtra as publicações. As datas filtram as publicações e as séries diárias.
O retrato da audiência e o resumo de formatos têm escopo próprio. Os valores de alcance podem repetir contas.</p>
<h2>Cobertura e qualidade</h2>
<p>{len(audit.inventory)} arquivos. {len(issues)} alertas de duplicidade, valores negativos ou inválidos.
O arquivo estrutura.csv detalha os campos vazios. Follows tem {d.follows.count()} valores em {len(d)} dias
do calendário analisado. A soma de novos seguidores difere conceitualmente do saldo e do total de seguidores.</p>
<h2>Totais mensais das séries diárias</h2>{months}
<p>O traço indica ausência. Meses parciais somam somente os dias com dados.</p>
<h2>Testes funcionais</h2>{tests_html}
<p><small>Python {info["python"]} · pandas {info["pandas"]} · {escape(manifest["sistema"])} ·
{escape(manifest.get("painel", "Sem captura"))} · {escape(manifest["utc"])}</small></p></html>"""
    (out / "relatorio.html").write_text(html, encoding="utf-8")


def iso(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use AAAA-MM-DD") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dados", type=Path, default=ROOT / "dados")
    parser.add_argument(
        "--painel", type=Path, default=ROOT / "CAEST_Radar_V3_CSV_Originais.html"
    )
    parser.add_argument("--saida", type=Path, default=ROOT / "resultados")
    parser.add_argument("--conta", default=CAEST, help="Nome da conta, sem @, ou todas")
    parser.add_argument("--inicio", type=iso)
    parser.add_argument("--fim", type=iso)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--so-python", action="store_true", help="Não abrir o navegador")
    group.add_argument(
        "--chrome", action="store_true", help="Usar Google Chrome já instalado"
    )
    args = parser.parse_args()
    if args.inicio and args.fim and args.fim < args.inicio:
        parser.error("a data final antecede a inicial")
    if args.conta == "todas":
        args.conta = ""
    if not args.dados.is_dir():
        parser.error(f"diretório ausente — {args.dados}")
    now = datetime.now(timezone.utc)
    out = args.saida / now.strftime("%Y%m%dT%H%M%S_%fZ")
    out.mkdir(parents=True, exist_ok=False)
    print("Resultados em", out.resolve())
    versions = {"python": platform.python_version()}
    for package in (
        "pandas",
        "numpy",
        "pytz",
        "tzdata",
        "python-dateutil",
        "six",
        "playwright",
        "greenlet",
        "pyee",
        "typing-extensions",
    ):
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = None
    manifest = {
        "utc": now.isoformat(),
        "sistema": platform.platform(),
        "arquitetura": platform.machine(),
        "versoes": versions,
        "sha256_script": digest(Path(__file__).read_bytes()),
        "filtros": {"conta": args.conta, "inicio": args.inicio, "fim": args.fim},
        "estado": "INCOMPLETO",
    }
    try:
        if versions["python"] != "3.13.5" or pd.__version__ != "2.2.3":
            raise ValueError("Use Python 3.13.5 e pandas 2.2.3 conforme o guia.")
        audit = Audit()
        audit.load(args.dados, out)
        posts, daily = audit.prepare(out)
        if args.conta and args.conta not in set(posts["Account username"]):
            raise ValueError(
                "Conta ausente. Opções — todas, "
                + ", ".join(sorted(posts["Account username"].unique()))
            )
        followers = total(audit.tables["seguidores"]["total"])
        p, d = subset(posts, daily, args.conta, args.inicio, args.fim)
        aggregates(p, d, audit.tables, out)
        values = calculate(p, d, followers)
        manifest["taxa"] = {
            "n": int(p.elegivel.sum()),
            "interacoes": total(p.numerador),
            "alcance": total(p.denominador),
            "percentual": values[4],
        }
        rows, tests = compare(values, {}), []
        save_csv(out, "comparacao", rows)
        if args.so_python:
            write_comparison(out, rows)
            manifest["estado"] = "SOMENTE PYTHON"
        else:
            rows, tests = run_browser(
                args, audit, posts, daily, followers, values, out, manifest
            )
            ok = (
                matches(rows)
                and len(tests) == 12
                and all(t[2] == "PASSOU" for t in tests)
            )
            manifest["estado"] = "CONFERIDO" if ok else "DIVERGÊNCIA"
        manifest["concordancias_numericas"] = sum(
            r["resultado"] == "CONFERE" for r in rows
        )
        manifest["testes_aprovados"] = sum(t[2] == "PASSOU" for t in tests)
        render_report(out, rows, tests, manifest, p, d, audit)
        print(
            manifest["estado"],
            "· testes aprovados",
            manifest["testes_aprovados"],
            "de 12",
        )
        return 1 if manifest["estado"] == "DIVERGÊNCIA" else 0
    except Exception as exc:
        manifest["erro"] = str(exc)
        print(f"Execução incompleta — {exc}", file=sys.stderr)
        return 2
    finally:
        save_json(out / "execucao.json", manifest)


if __name__ == "__main__":
    sys.exit(main())
