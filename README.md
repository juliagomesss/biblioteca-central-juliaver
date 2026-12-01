# Biblioteca Central

Sistema centralizado de gerenciamento de biblioteca com Flask.

## Iniciar

1. Instale Python 3.11 ou superior.
2. Abra o terminal do VS Code nesta pasta.
3. Instale as dependências:

```bash
pip install -r requirements.txt
```

4. (Recomendado) Crie seu arquivo `.env` copiando `.env.example`. No PowerShell do VS Code, use:

```powershell
Copy-Item .env.example .env
```

5. Gere uma chave secreta aleatória sempre que precisar criar ou trocar a `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Copie o resultado e cole no `.env`, depois de `SECRET_KEY=`. Não compartilhe essa chave e nunca envie o arquivo `.env` ao GitHub.

6. Execute o sistema:

```bash
flask run
```

7. Acesse http://127.0.0.1:5000. Na primeira abertura, crie o Administrador Geral com seus próprios dados.

O banco e as tabelas são criados automaticamente. Não é necessário criar tabelas manualmente nem executar comandos SQL.

## Banco de dados e acesso em mais de um computador

**Atenção: o SQLite padrão não sincroniza computadores.** Ele salva os registros no arquivo `instance/biblioteca.db` da máquina em que o sistema está sendo executado. Por isso, ao abrir uma cópia do projeto em outro computador, esse outro computador terá outro banco (inicialmente vazio). O arquivo do banco também é ignorado pelo Git de propósito; não é seguro nem confiável tentar sincronizá-lo pelo GitHub.

Se a equipe precisa enxergar os mesmos usuários, livros e empréstimos em computadores diferentes, é necessário usar um banco PostgreSQL hospedado na internet. Faça assim:

1. Crie um banco PostgreSQL em um serviço como Neon, Supabase ou Render.
2. Copie a URL de conexão PostgreSQL fornecida pelo serviço.
3. Em **cada computador** (ou nas variáveis de ambiente da hospedagem), configure a variável `DATABASE_URL` com essa mesma URL. No `.env`, ela fica assim:

```env
DATABASE_URL=postgresql+psycopg://USUARIO:SENHA@HOST:5432/NOME_DO_BANCO
SECRET_KEY=COLE_AQUI_A_CHAVE_GERADA
```

4. Instale as dependências com `pip install -r requirements.txt` e inicie com `flask run`.

Quando `DATABASE_URL` estiver configurada, o aplicativo usa o PostgreSQL em vez do SQLite local. Todas as máquinas que usam a mesma URL passam a consultar o mesmo banco. **Não publique a URL nem a senha no GitHub.** Cadastre os mesmos valores como variáveis privadas no serviço de hospedagem, se aplicável.

### E os dados que já estão no meu computador?

Os dados existentes em `instance/biblioteca.db` continuam no banco SQLite antigo; configurar PostgreSQL não os copia automaticamente. Antes de trocar o banco usado pela equipe, é necessário fazer uma migração/importação dos registros existentes. Guarde uma cópia de segurança do arquivo `instance/biblioteca.db` até confirmar que os dados foram transferidos corretamente.

Para uso em apenas um computador, não configure `DATABASE_URL`: o sistema continuará usando o SQLite local automaticamente.

## Recursos

- Administrador Geral criado no primeiro acesso, sem senha padrão.
- Login com hash seguro de senha e proteção CSRF.
- Gestão de usuários e permissões.
- Catálogo, exemplares, leitores, empréstimos, devoluções e reservas.
- Avaliações de conservação, recomendações e notificações.
- **Solicitações internas:** qualquer servidor pode abrir demandas de trabalho, manutenção, aquisição ou organização, definir prioridade e prazo, indicar responsável e acompanhar o andamento.
- **Conversa por solicitação:** todos os servidores podem trocar mensagens, dúvidas e atualizações dentro de cada demanda, mantendo o histórico centralizado.
- **Indicadores de não lidos:** bolinhas brancas individuais no menu para solicitações ainda não visualizadas e notificações abertas ainda não lidas. A leitura é registrada por servidor.
- **Importação local do acervo:** o Administrador Geral pode importar arquivos XLSX ou CSV, conferir uma prévia, identificar duplicidades e validar dados antes da gravação. O sistema reconhece variações comuns nos nomes das colunas e gera códigos internos quando não forem fornecidos.
- **Privacidade na importação:** a leitura é feita localmente com OpenPyXL e biblioteca padrão do Python. Nenhum dado é enviado para IA ou serviço externo; a importação é transacional e limitada a 5 MB e 5.000 linhas.
- Auditoria e painel.

## Importação do acervo

O Administrador Geral encontra **Importar acervo** no menu lateral e também no topo da página **Acervo**. Use o botão **Baixar modelo de planilha** para obter um XLSX de exemplo. As colunas obrigatórias são Título e Autor; as demais são opcionais. A prévia deve ser confirmada para gravar os registros. Não existe uma página separada de Gerência: os indicadores ficam no Painel inicial, e as ações administrativas ficam em suas respectivas áreas.

## Testes

```bash
pytest
```


## Atualização da correção de templates

Esta distribuição corrige o filtro de status do catálogo: a rota envia uma lista simples de textos e o template percorre `statuses` sem desempacotamento de tuplas. Para garantir que a correção seja utilizada, feche o servidor Flask, extraia esta versão e execute o comando dentro da pasta `biblioteca_central_pronto` que contém `run.py` e `requirements.txt`. Não reutilize uma cópia antiga da pasta.


## Operações de cadastro, edição e exclusão (CRUD)

As telas de acervo, exemplares, leitores, empréstimos, reservas, avaliações, recomendações, usuários e solicitações possuem operações de edição e/ou exclusão conforme a integridade dos vínculos. Registros com histórico de empréstimos, avaliações, auditoria ou mensagens são preservados: quando a exclusão física apagaria rastreabilidade, o sistema bloqueia a ação ou utiliza arquivamento/desativação/cancelamento. Notificações são geradas pelo próprio sistema; podem ser lidas e resolvidas e a exclusão fica restrita ao Administrador Geral. Auditoria e relatórios são intencionalmente somente leitura.
# Biblioteca-Central

