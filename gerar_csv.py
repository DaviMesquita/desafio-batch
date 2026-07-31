#!/usr/bin/env python3
"""Converte um arquivo JSONL de clubes de futebol em clubs.csv e players.csv.

Uso:
    python gerar_csv.py
    python gerar_csv.py --entrada outro_arquivo.jsonl
    python gerar_csv.py --skipped

Somente biblioteca padrao. O arquivo de entrada e lido linha a linha (streaming)
e os arquivos de saida sao escritos simultaneamente, em uma unica passagem.
"""

import argparse
import csv
import json
import os
import re
import sys
import unicodedata
from datetime import date

DIRETORIO_SCRIPT = os.path.dirname(os.path.abspath(__file__))
ENTRADA_PADRAO = "sample_clubes.jsonl"

ARQUIVO_CLUBS = os.path.join(DIRETORIO_SCRIPT, "clubs.csv")
ARQUIVO_PLAYERS = os.path.join(DIRETORIO_SCRIPT, "players.csv")
ARQUIVO_SKIPPED = os.path.join(DIRETORIO_SCRIPT, "skipped.csv")

CAMPEONATOS_ACEITOS = {"SERIEA", "SERIEB"}
INTERVALO_PROGRESSO = 10000

# (cabecalho do csv, chave no jsonl)
COLUNAS_CLUBS = [
    ("Id do Clube", "club_id"),
    ("Nome", "name"),
    ("Campeonato", "championship"),
    ("Data de Fundação", "founding_date"),
    ("Cidade", "city"),
    ("Estado", "state"),
    ("País", "country"),
    ("Estádio", "stadium"),
    ("Presidente", "president"),
    ("Apelido", "nickname"),
    ("Cores", "colors"),
]

COLUNAS_PLAYERS = [
    ("Id do Clube", "club_id"),
    ("Id do Jogador", "player_id"),
    ("Nome", "name"),
    ("Idade", "age"),
    ("Gols", "goals"),
    ("Data de Estreia", "debut_date"),
    ("Posição", "position"),
    ("Número da Camisa", "shirt_number"),
]

COLUNAS_SKIPPED = ["Linha", "Motivo", "Conteudo"]

# Datas sao tratadas como texto sempre que possivel.
CAMPOS_DATA = {"founding_date", "debut_date"}


# ---------------------------------------------------------------- normalizacao


def texto(valor):
    """Converte qualquer valor do json em texto pronto para o csv."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, float) and valor.is_integer():
        # evita 10.0 no lugar de 10
        return str(int(valor))
    if isinstance(valor, (dict, list, tuple)):
        return json.dumps(valor, ensure_ascii=False)
    return str(valor).strip()


def normalizar_campeonato(valor):
    """SERIE A, Série-A, serie_a, ' serieA ' -> SERIEA."""
    bruto = texto(valor)
    if not bruto:
        return ""
    sem_acento = unicodedata.normalize("NFKD", bruto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]", "", sem_acento.upper())


def normalizar_data(valor):
    """Devolve yyyy-MM-dd ou string vazia quando nao for uma data valida.

    Aceita separadores - e /, formato brasileiro dd/mm/yyyy, formato iso
    yyyy-mm-dd e datahora (com ou sem zona), da qual so a data e usada.
    Ambiguidade: se o primeiro bloco tem 4 digitos assume yyyy-mm-dd, se o
    ultimo bloco tem 4 digitos assume dd-mm-yyyy.
    """
    bruto = texto(valor)
    if not bruto:
        return ""

    # 2024-01-18T10:00:00Z / 2024-01-18 10:00:00 -> 2024-01-18
    somente_data = re.split(r"[T\s]", bruto, maxsplit=1)[0]

    partes = re.split(r"[-/]", somente_data)
    if len(partes) != 3 or not all(p.isdigit() for p in partes):
        return ""

    if len(partes[0]) == 4:
        ano, mes, dia = partes
    elif len(partes[2]) == 4:
        dia, mes, ano = partes
    else:
        return ""

    try:
        return date(int(ano), int(mes), int(dia)).isoformat()
    except ValueError:
        return ""


def normalizar_cores(valor):
    """Devolve as cores separadas por | (aceita lista, string unica ou dict)."""
    if valor is None:
        return ""
    if isinstance(valor, (list, tuple)):
        itens = list(valor)
    elif isinstance(valor, dict):
        itens = list(valor.values())
    else:
        itens = [valor]

    cores = [texto(item) for item in itens]
    return "|".join(cor for cor in cores if cor)


def como_lista_de_jogadores(valor):
    """players pode vir como lista, como objeto unico ou ausente.

    Devolve (lista_de_jogadores, formato_inesperado).
    """
    if valor is None or valor == "":
        return [], False
    if isinstance(valor, dict):
        return [valor], False
    if isinstance(valor, (list, tuple)):
        return list(valor), False
    return [], True


def valor_da_coluna(objeto, chave, extra=None):
    """Le uma chave do objeto aplicando a normalizacao adequada."""
    if extra and chave in extra:
        return extra[chave]
    bruto = objeto.get(chave)
    if chave in CAMPOS_DATA:
        return normalizar_data(bruto)
    if chave == "colors":
        return normalizar_cores(bruto)
    return texto(bruto)


# ------------------------------------------------------------------- execucao


def resolver_entrada(argumento):
    """Caminho do arquivo de entrada (relativo ao cwd, com fallback no script)."""
    if argumento is None:
        return os.path.join(DIRETORIO_SCRIPT, ENTRADA_PADRAO)
    if not os.path.isfile(argumento) and not os.path.isabs(argumento):
        alternativa = os.path.join(DIRETORIO_SCRIPT, argumento)
        if os.path.isfile(alternativa):
            return alternativa
    return argumento


def abrir_entrada(caminho):
    """Primeira validacao: sem arquivo legivel o script encerra com falha."""
    try:
        return open(caminho, "r", encoding="utf-8-sig", errors="replace")
    except OSError as erro:
        sys.stderr.write("ERRO: nao foi possivel abrir o arquivo de entrada "
                         "'{0}': {1}\n".format(caminho, erro))
        sys.exit(1)


def novo_writer(caminho, cabecalho):
    arquivo = open(caminho, "w", encoding="utf-8", newline="")
    # QUOTE_MINIMAL + quotechar '"' + doublequote = escape no padrao RFC 4180
    writer = csv.writer(arquivo, delimiter=",", quotechar='"',
                        quoting=csv.QUOTE_MINIMAL, doublequote=True,
                        lineterminator="\r\n")
    writer.writerow(cabecalho)
    return arquivo, writer


def processar(entrada, writer_clubs, writer_players, writer_skipped):
    """Passagem unica pelo jsonl escrevendo os csvs em paralelo."""
    total_linhas = 0
    clubes_escritos = 0
    jogadores_escritos = 0
    motivos = {}

    def registrar_skip(numero_linha, motivo, conteudo):
        motivos[motivo] = motivos.get(motivo, 0) + 1
        if writer_skipped is not None:
            writer_skipped.writerow([numero_linha, motivo, conteudo])

    for linha in entrada:
        total_linhas += 1
        if total_linhas % INTERVALO_PROGRESSO == 0:
            print("... {0} linhas lidas".format(total_linhas), flush=True)

        conteudo = linha.strip()

        if not conteudo:
            registrar_skip(total_linhas, "linha vazia", "")
            continue

        try:
            clube = json.loads(conteudo)
        except Exception as erro:  # json invalido nao interrompe o processo
            registrar_skip(total_linhas, "json invalido: {0}".format(erro), conteudo)
            continue

        try:
            if not isinstance(clube, dict):
                registrar_skip(total_linhas, "linha nao e um objeto json", conteudo)
                continue

            if normalizar_campeonato(clube.get("championship")) not in CAMPEONATOS_ACEITOS:
                registrar_skip(total_linhas, "championship invalido", conteudo)
                continue

            club_id = texto(clube.get("club_id"))
            if not club_id:
                registrar_skip(total_linhas, "club_id ausente", conteudo)
                continue

            writer_clubs.writerow(
                [valor_da_coluna(clube, chave, {"club_id": club_id})
                 for _, chave in COLUNAS_CLUBS]
            )
            clubes_escritos += 1

            jogadores, formato_inesperado = como_lista_de_jogadores(clube.get("players"))
            if formato_inesperado:
                registrar_skip(total_linhas,
                               "players em formato inesperado (clube escrito, "
                               "jogadores ignorados)", conteudo)

            for jogador in jogadores:
                if not isinstance(jogador, dict):
                    registrar_skip(total_linhas,
                                   "jogador em formato inesperado (clube escrito)",
                                   conteudo)
                    continue
                try:
                    writer_players.writerow(
                        [valor_da_coluna(jogador, chave, {"club_id": club_id})
                         for _, chave in COLUNAS_PLAYERS]
                    )
                    jogadores_escritos += 1
                except Exception as erro:
                    registrar_skip(total_linhas,
                                   "erro ao escrever jogador: {0}".format(erro),
                                   conteudo)

        except Exception as erro:  # rede de seguranca: nada derruba o loop
            registrar_skip(total_linhas,
                           "erro inesperado: {0}".format(erro), conteudo)
            continue

    return total_linhas, clubes_escritos, jogadores_escritos, motivos


def imprimir_resumo(caminho_entrada, gerou_skipped, total_linhas,
                    clubes_escritos, jogadores_escritos, motivos):
    ignorados = sum(motivos.values())
    print("")
    print("=" * 52)
    print("Arquivo de entrada .: {0}".format(caminho_entrada))
    print("Linhas percorridas .: {0}".format(total_linhas))
    print("Clubes escritos ....: {0}  ({1})".format(clubes_escritos, ARQUIVO_CLUBS))
    print("Jogadores escritos .: {0}  ({1})".format(jogadores_escritos, ARQUIVO_PLAYERS))
    print("Registros ignorados : {0}{1}".format(
        ignorados, "  ({0})".format(ARQUIVO_SKIPPED) if gerou_skipped else ""))
    for motivo in sorted(motivos, key=lambda m: (-motivos[m], m)):
        print("    - {0}: {1}".format(motivo, motivos[motivo]))
    if not gerou_skipped and ignorados:
        print("    (use --skipped para gerar o detalhamento linha a linha)")
    print("=" * 52)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Gera clubs.csv e players.csv a partir de um jsonl de clubes.")
    parser.add_argument(
        "--entrada", default=None,
        help="arquivo jsonl de entrada (padrao: {0} no diretorio do script)".format(
            ENTRADA_PADRAO))
    parser.add_argument(
        "--skipped", action="store_true",
        help="tambem gera skipped.csv com cada linha ignorada e o motivo")
    args = parser.parse_args(argv)

    caminho_entrada = resolver_entrada(args.entrada)

    # validacao numero 1: entrada legivel
    entrada = abrir_entrada(caminho_entrada)

    arquivo_clubs = arquivo_players = arquivo_skipped = None
    try:
        arquivo_clubs, writer_clubs = novo_writer(
            ARQUIVO_CLUBS, [nome for nome, _ in COLUNAS_CLUBS])
        arquivo_players, writer_players = novo_writer(
            ARQUIVO_PLAYERS, [nome for nome, _ in COLUNAS_PLAYERS])

        writer_skipped = None
        if args.skipped:
            arquivo_skipped, writer_skipped = novo_writer(
                ARQUIVO_SKIPPED, COLUNAS_SKIPPED)

        resultado = processar(entrada, writer_clubs, writer_players, writer_skipped)
    finally:
        for arquivo in (entrada, arquivo_clubs, arquivo_players, arquivo_skipped):
            if arquivo is not None:
                arquivo.close()

    imprimir_resumo(caminho_entrada, args.skipped, *resultado)
    return 0


if __name__ == "__main__":
    sys.exit(main())
