# Conversas salvas e gestão de operadores

**Objetivo:** o chat sobrevive a recarregar e a sair, numa barra lateral de conversas; um administrador cadastra
operadores pelo painel. Aprovado em 2026-12-17.

## Decisões
- **Identidade por pessoa.** Hoje a memória é indexada pelo cliente OAuth do papel (`analyst-client`), comum a
  todos os analistas. O BFF passa a enviar uma asserção curta e assinada (HS256, 2 min, `PERSON_ASSERTION_KEY`)
  com a pessoa; o orquestrador só a aceita junto do token do mesmo cliente. Ator da memória: `cliente@pessoa`.
  O agente continua sem carregar o token da pessoa (ADR 0018). O cofre de pseudônimos continua por papel, porque
  o gateway resolve pelo cliente; por isso o ator inclui o papel: mudar de papel começa memória nova.
- **Conversas junto da memória do agente** (SQLite do orquestrador): texto já pseudonimizado, mesma expiração,
  mesma exclusão LGPD. Descartados: `localStorage` (CPF em claro na máquina) e banco do BFF (segunda cópia).
  Pergunta bloqueada, resposta sinalizada ou com erro não é guardada, como já era na memória.
- **Época do cofre.** O Valkey local não persiste: se reiniciar, a numeração recomeça e um `<CPF_1>` antigo
  apontaria para outro cliente. O cofre ganha um id de época; quando muda, os pseudônimos antigos guardados viram
  texto sem referência (`[CPF]`) e os fatos que os citavam são apagados.
- **Admin no painel, senhas no Keycloak.** Cliente `panel-admin` (service account) só com gestão de usuários.
  Papel `admin` separado: não conversa, não revela, não aprova. Senha provisória mostrada uma vez, trocada no
  primeiro acesso. Desativar, trocar papel ou redefinir senha encerra as sessões da pessoa. Não há exclusão pelo
  painel: um nome reutilizado herdaria conversas.
- **Keycloak em volume**, para os cadastros sobreviverem à recriação do contêiner.

## Fora do escopo
Envio de e-mail, busca no histórico, compartilhar conversa, admin ler conversas.

## Etapas
1. Asserção de pessoa (`security/auth/person.py`), BFF envia, orquestrador verifica, ator por pessoa, exclusão
   LGPD cobre todas as pessoas do papel.
2. Época do cofre e limpeza de pseudônimos órfãos.
3. Conversas: armazenamento, operações no orquestrador, rotas do BFF, barra lateral.
4. Realm: papel `admin`, `panel-admin`, proteção a força bruta, volume.
5. Operadores: caso de uso, adaptador do Keycloak, rotas, tela.
6. Verificação com Keycloak e navegador reais; ADR 0026, site, GIFs intactos.

## Casos de atenção (cada um com teste)
- Asserção ausente, vencida, forjada ou de outro cliente.
- Abrir o id de conversa de outra pessoa.
- Excluir um CPF quando várias pessoas do papel falaram dele.
- Admin tentando conversar, revelar ou se desativar.
- Operador desativado com sessão aberta.
