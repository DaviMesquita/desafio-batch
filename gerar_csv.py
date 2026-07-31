#!/usr/bin/env python3
"""Converte um arquivo JSONL de clubes de futebol em clubs.csv e players.csv.

Uso:
    python gerar_csv.py
    python gerar_csv.py --entrada outro_arquivo.jsonl
    python gerar_csv.py --skipped

Somente biblioteca padrão. O arquivo de entrada é lido linha a linha (streaming)
e os arquivos de saída são escritos simultaneamente, em uma única passagem.
"""

import argparse
import csv
import json
import math
import os
import re
import sys
import unicodedata
from datetime import date

DIRETORIO_SCRIPT = os.path.dirname(os.path.abspath(__file__))
ENTRADA_PADRAO = "sample_clubes.jsonl"
EXTENSAO_EXIGIDA = ".jsonl"

ARQUIVO_CLUBS = os.path.join(DIRETORIO_SCRIPT, "clubs.csv")
ARQUIVO_PLAYERS = os.path.join(DIRETORIO_SCRIPT, "players.csv")
ARQUIVO_SKIPPED = os.path.join(DIRETORIO_SCRIPT, "skipped.csv")

# chave normalizada -> valor gravado no csv
CAMPEONATOS_ACEITOS = {"SERIEA": "SERIE A", "SERIEB": "SERIE B"}

INTERVALO_PROGRESSO = 10000

# (cabeçalho do csv, chave no jsonl)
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

COLUNAS_SKIPPED = ["Linha do JSONL", "Motivo", "Detalhe"]

CAMPOS_DATA = {"founding_date", "debut_date"}


# --------------------------------------------------------------- normalização


def texto(valor):
    """Converte qualquer valor do json em texto pronto para o csv."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, float):
        if not math.isfinite(valor):
            return ""  # NaN / inf (inclusive por overflow, ex.: 1e400) viram vazio
        if valor.is_integer():
            return str(int(valor))  # evita 10.0 no lugar de 10
    if isinstance(valor, (dict, list, tuple)):
        return json.dumps(valor, ensure_ascii=False)
    return str(valor).strip()


def constante_json_para_nulo(_nome):
    """NaN / Infinity / -Infinity no json viram nulo (campo vazio no csv)."""
    return None


def normalizar_campeonato(valor):
    """SERIE A, Série-A, serie_a, ' serieA ' -> SERIEA."""
    bruto = texto(valor)
    if not bruto:
        return ""
    sem_acento = unicodedata.normalize("NFKD", bruto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]", "", sem_acento.upper())


def classificar_campeonato(valor):
    """Devolve 'SERIE A' / 'SERIE B' ou vazio quando não é uma série aceita.

    Usa endswith para aceitar prefixos do tipo 'Campeonato Brasileiro Série A'.
    """
    normalizado = normalizar_campeonato(valor)
    if not normalizado:
        return ""
    for chave, rotulo in CAMPEONATOS_ACEITOS.items():
        if normalizado.endswith(chave):
            return rotulo
    return ""


def normalizar_data(valor):
    """Devolve yyyy-MM-dd ou string vazia quando não for uma data válida.

    Aceita separadores - e /, formato brasileiro dd/mm/yyyy, formato ISO
    yyyy-mm-dd e datahora (com ou sem zona), da qual só a data é usada.
    Ambiguidade: primeiro bloco com 4 dígitos -> yyyy-mm-dd; último bloco com
    4 dígitos -> dd-mm-yyyy, com fallback para mm-dd-yyyy quando o mês passa
    de 12 e o dia cabe em mês (ex.: 12/25/2020).
    """
    bruto = texto(valor)
    if not bruto:
        return ""

    # 2024-01-18T10:00:00Z / 2024-01-18 10:00:00 -> 2024-01-18
    somente_data = re.split(r"[T\s]", bruto, maxsplit=1)[0]

    partes = re.split(r"[-/]", somente_data)
    if len(partes) != 3 or not all(p.isdigit() for p in partes):
        return ""

    try:
        if len(partes[0]) == 4:
            candidatos = [(int(partes[0]), int(partes[1]), int(partes[2]))]
        elif len(partes[2]) == 4:
            dia, mes, ano = (int(p) for p in partes)
            candidatos = [(ano, mes, dia)]
            if mes > 12 and dia <= 12:
                candidatos.append((ano, dia, mes))
        else:
            return ""
    except ValueError:
        return ""

    for ano, mes, dia in candidatos:
        try:
            return date(ano, mes, dia).isoformat()
        except ValueError:
            continue
    return ""


def normalizar_cores(valor):
    """Cores separadas por |. Se não vier em lista, o campo fica vazio."""
    if not isinstance(valor, list):
        return ""
    cores = [texto(item) for item in valor]
    return "|".join(cor for cor in cores if cor)


def como_lista_de_jogadores(valor):
    """players pode vir como lista, como objeto único ou ausente.

    Devolve (lista_de_jogadores, formato_inesperado).
    """
    if valor is None or valor == "":
        return [], False
    if isinstance(valor, dict):
        return [valor], False
    if isinstance(valor, list):
        return valor, False
    return [], True


def valor_da_coluna(objeto, chave, extra=None):
    """Lê uma chave do objeto aplicando a normalização adequada."""
    if extra and chave in extra:
        return extra[chave]
    bruto = objeto.get(chave)
    if chave in CAMPOS_DATA:
        return normalizar_data(bruto)
    if chave == "colors":
        return normalizar_cores(bruto)
    return texto(bruto)


# ------------------------------------------------------------------- execução


def resolver_entrada(argumento):
    """Caminho do arquivo de entrada (relativo ao cwd, com fallback no script)."""
    if argumento is None:
        return os.path.join(DIRETORIO_SCRIPT, ENTRADA_PADRAO)
    if not os.path.isfile(argumento) and not os.path.isabs(argumento):
        alternativa = os.path.join(DIRETORIO_SCRIPT, argumento)
        if os.path.isfile(alternativa):
            return alternativa
    return argumento


def validar_extensao(caminho):
    """Só .jsonl é aceito; qualquer outro formato encerra com falha."""
    if os.path.splitext(caminho)[1].lower() != EXTENSAO_EXIGIDA:
        sys.stderr.write("ERRO: o arquivo de entrada '{0}' não é {1}; a entrada "
                         "precisa ser um arquivo JSON Lines.\n".format(
                             caminho, EXTENSAO_EXIGIDA))
        sys.exit(1)


def abrir_entrada(caminho):
    """Primeira validação: sem arquivo legível o script encerra com falha."""
    try:
        return open(caminho, "r", encoding="utf-8-sig", errors="replace")
    except OSError as erro:
        sys.stderr.write("ERRO: não foi possível abrir o arquivo de entrada "
                         "'{0}': {1}\n".format(caminho, erro))
        sys.exit(1)


def verificar_saidas_gravaveis(caminhos):
    """Devolve uma mensagem de erro se algum csv existente estiver travado.

    Evita descobrir no meio do processamento que o clubs.csv está aberto no
    Excel. Abre em modo 'a' para não truncar nada durante o teste.
    """
    for caminho in caminhos:
        if not os.path.exists(caminho):
            continue
        try:
            open(caminho, "a").close()
        except OSError as erro:
            return ("ERRO: o arquivo de saída '{0}' está em uso ou sem permissão "
                    "de escrita ({1}).\nFeche o arquivo (Excel, editor) e rode "
                    "novamente.\n".format(caminho, erro))
    return None


def fechar_arquivos(*arquivos):
    """Fecha todos os arquivos e devolve o primeiro erro encontrado.

    O close() faz o flush final: se o disco encheu, é aqui que o erro aparece,
    então ele não pode ser engolido nem impedir o fechamento dos demais.
    """
    primeiro_erro = None
    for arquivo in arquivos:
        if arquivo is None:
            continue
        try:
            arquivo.close()
        except OSError as erro:
            if primeiro_erro is None:
                primeiro_erro = erro
    return primeiro_erro


def novo_writer(caminho, cabecalho):
    arquivo = open(caminho, "w", encoding="utf-8-sig", errors="replace", newline="")
    # QUOTE_MINIMAL + quotechar '"' + doublequote = escape no padrão RFC 4180
    writer = csv.writer(arquivo, delimiter=",", quotechar='"',
                        quoting=csv.QUOTE_MINIMAL, doublequote=True,
                        lineterminator="\r\n")
    writer.writerow(cabecalho)
    return arquivo, writer


def processar(entrada, writer_clubs, writer_players, writer_skipped):
    """Passagem única pelo jsonl escrevendo os csvs em paralelo."""
    total_linhas = 0
    clubes_escritos = 0
    jogadores_escritos = 0
    motivos = {}
    erro_fatal = None

    def registrar_skip(numero_linha, motivo, detalhe=""):
        # o motivo é sempre curto e fixo para agrupar no resumo;
        # o texto variável (mensagem de erro, valor do campo) vai em detalhe.
        motivos[motivo] = motivos.get(motivo, 0) + 1
        if writer_skipped is not None:
            writer_skipped.writerow([numero_linha, motivo, detalhe])

    # o for também fica dentro do try: falha de leitura no meio do arquivo
    # (rede caindo, disco com defeito) precisa abortar, não passar batido.
    try:
        for linha in entrada:
            total_linhas += 1
            if total_linhas % INTERVALO_PROGRESSO == 0:
                print("... {0} linhas lidas".format(total_linhas), flush=True)

            conteudo = linha.strip()

            if not conteudo:
                continue  # linha vazia é ignorada silenciosamente

            try:
                clube = json.loads(conteudo, parse_constant=constante_json_para_nulo)
            except Exception as erro:  # json inválido não interrompe o processo
                registrar_skip(total_linhas, "json inválido", str(erro))
                continue

            try:
                if not isinstance(clube, dict):
                    registrar_skip(total_linhas, "linha não é um objeto json",
                                   type(clube).__name__)
                    continue

                campeonato = classificar_campeonato(clube.get("championship"))
                if not campeonato:
                    registrar_skip(total_linhas, "championship inválido",
                                   texto(clube.get("championship")))
                    continue

                club_id = texto(clube.get("club_id"))
                if not club_id:
                    registrar_skip(total_linhas, "club_id ausente")
                    continue

                extra_clube = {"club_id": club_id, "championship": campeonato}
                writer_clubs.writerow(
                    [valor_da_coluna(clube, chave, extra_clube)
                     for _, chave in COLUNAS_CLUBS]
                )
                clubes_escritos += 1

                jogadores, formato_inesperado = como_lista_de_jogadores(clube.get("players"))
                if formato_inesperado:
                    registrar_skip(total_linhas, "players em formato inesperado",
                                   "club_id={0} (clube escrito, jogadores ignorados)".format(club_id))

                for jogador in jogadores:
                    try:
                        if not isinstance(jogador, dict):
                            registrar_skip(total_linhas, "jogador em formato inesperado",
                                           "club_id={0}".format(club_id))
                            continue

                        player_id = texto(jogador.get("player_id"))
                        if not player_id:
                            registrar_skip(total_linhas, "player_id ausente",
                                           "club_id={0}".format(club_id))
                            continue

                        writer_players.writerow(
                            [valor_da_coluna(jogador, chave,
                                             {"club_id": club_id, "player_id": player_id})
                             for _, chave in COLUNAS_PLAYERS]
                        )
                        jogadores_escritos += 1
                    except OSError:
                        raise  # falha de escrita não vira skip
                    except Exception as erro:
                        registrar_skip(total_linhas, "erro inesperado no jogador",
                                       str(erro))

            except OSError:
                raise  # falha de escrita não vira skip
            except Exception as erro:  # rede de segurança: nada derruba o loop
                registrar_skip(total_linhas, "erro inesperado no clube", str(erro))
                continue

    except OSError as erro:
        # disco cheio, arquivo removido, rede caindo: para tudo e sinaliza,
        # porque um csv truncado com exit 0 é pior do que uma falha explícita.
        erro_fatal = erro

    return total_linhas, clubes_escritos, jogadores_escritos, motivos, erro_fatal


def imprimir_resumo(caminho_entrada, gerou_skipped, total_linhas,
                    clubes_escritos, jogadores_escritos, motivos, falha=None):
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
    if falha is not None:
        sys.stdout.flush()
        sys.stderr.write(
            "\n*** EXECUÇÃO INTERROMPIDA POR FALHA DE LEITURA/ESCRITA ***\n"
            "{0}\n"
            "ATENÇÃO: os arquivos de saída estão INCOMPLETOS; os números acima\n"
            "referem-se apenas ao que foi processado até a interrupção.\n".format(falha))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Gera clubs.csv e players.csv a partir de um jsonl de clubes.")
    parser.add_argument(
        "--entrada", default=None,
        help="arquivo jsonl de entrada (padrão: {0} no diretório do script)".format(
            ENTRADA_PADRAO))
    parser.add_argument(
        "--skipped", action="store_true",
        help="também gera skipped.csv com cada linha ignorada e o motivo")
    args = parser.parse_args(argv)

    caminho_entrada = resolver_entrada(args.entrada)

    # validação número 1: entrada precisa ser um .jsonl legível
    validar_extensao(caminho_entrada)
    entrada = abrir_entrada(caminho_entrada)

    # validação número 2: nenhum csv de saída pode estar travado
    saidas = [ARQUIVO_CLUBS, ARQUIVO_PLAYERS]
    if args.skipped:
        saidas.append(ARQUIVO_SKIPPED)
    impedimento = verificar_saidas_gravaveis(saidas)
    if impedimento:
        entrada.close()
        sys.stderr.write(impedimento)
        sys.exit(1)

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
    except OSError as erro:  # falha ao criar/abrir os csvs de saída
        fechar_arquivos(entrada, arquivo_clubs, arquivo_players, arquivo_skipped)
        sys.stderr.write("ERRO: falha ao gravar os arquivos de saída: "
                         "{0}\n".format(erro))
        sys.exit(1)

    # o close() faz o flush final; um erro aqui também significa csv incompleto
    erro_ao_fechar = fechar_arquivos(entrada, arquivo_clubs, arquivo_players,
                                    arquivo_skipped)

    total_linhas, clubes, jogadores, motivos, erro_fatal = resultado
    falha = erro_fatal or erro_ao_fechar
    imprimir_resumo(caminho_entrada, args.skipped, total_linhas, clubes,
                    jogadores, motivos, falha)
    return 1 if falha else 0


if __name__ == "__main__":
    sys.exit(main())
