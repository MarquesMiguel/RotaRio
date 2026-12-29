# Como colaborar com o RotaRio

Que bom ter você aqui! O RotaRio é aberto a todo mundo, e **não é preciso programar para ajudar**.

## Jeitos de ajudar

- **Andar de ônibus:** conferir se as paradas e os horários do site batem com a rua.
- **Testar o site:** no seu celular, em outro navegador ou com leitor de tela.
- **Contar o que confundiu você:** se um texto não ficou claro, isso já é um problema para resolver.
- **Dar ideias** ou **escrever código**.

Para começar, veja as [issues abertas](https://github.com/MarquesMiguel/RotaRio/issues). As marcadas com `good first issue` são boas para a primeira vez. Se quiser pegar uma, comente nela, para ninguém fazer o mesmo trabalho. Se nenhuma servir, [abra uma nova](https://github.com/MarquesMiguel/RotaRio/issues/new/choose).

Pode escrever em português. O código, os comentários, os commits e os PRs são em inglês; se inglês for difícil para você, escreva em português, e a gente ajuda a traduzir.

## O que não publicar aqui

As issues são públicas. Por favor, não coloque:

- **seu endereço ou um trajeto que mostre onde você mora:** use um lugar conhecido por perto;
- **nomes, fotos ou histórias de vítimas**, nem relatos de tiroteios;
- **senhas ou chaves de acesso**.

## Rodar no seu computador

Você precisa do [Git](https://git-scm.com/), do [uv](https://docs.astral.sh/uv/) (que instala o Python certo) e, para uma parte dos testes, do [Node](https://nodejs.org/) 22.7 ou mais novo. Se for enviar uma mudança, faça antes um fork e baixe o seu fork.

```bash
git clone https://github.com/MarquesMiguel/RotaRio.git
cd RotaRio
uv sync
uv run uvicorn rotario.api:app --host 127.0.0.1 --port 8001
```

Depois, abra <http://127.0.0.1:8001>. Os dados de que o site precisa já vêm no repositório. Não é preciso ter senha nenhuma: a do Fogo Cruzado só serve para baixar os registros de novo.

## Testar

```bash
uv run playwright install --only-shell chromium   # só na primeira vez, cerca de 300 MB
uv run ruff check .
uv run ruff format --check .
uv run pytest
node --test tests/*.test.mjs
```

Dois testes aparecem como pulados (`skipped`), e isso é normal: eles precisam dos registros do Fogo Cruzado, que não estão no repositório.

O GitHub roda as mesmas checagens em cada PR. Na sua primeira contribuição, elas esperam a liberação de quem mantém o projeto.

## Entender o código

O [README](README.md) mostra o que há em cada pasta. As regras da busca e da comparação, com as medições e os limites, estão nas [notas técnicas](docs/TECHNICAL.md), em inglês.

## Enviar uma mudança

1. **Mudança pequena** (um texto, um erro simples): pode mandar o PR direto.
2. **Mudança grande**, ou qualquer uma na busca ou no cálculo da exposição: converse antes em uma issue. Um erro ali pode enganar quem usa o site.
3. Crie uma branch, faça uma coisa por PR e conte o que mudou, por quê e **o que você não testou**.
4. Miguel Marques lê e faz o merge. Cada merge publica o site.

### Testes

O resultado esperado de um teste vem **de fora do código**: um número oficial, uma conta feita à mão ou um caso real confirmado. Nunca copie o que o código respondeu. Em mudanças de lógica, mostre na issue uma tabela curta com situação, resultado esperado e fonte, antes de programar. Se um teste já aprovado falhar, corrija o código, e não o teste.

### Usar agentes de IA

Pode usar. As regras para agentes estão no [CLAUDE.md](CLAUDE.md); se o seu não lê esse arquivo sozinho, peça para ele ler. Quem envia responde pelo que enviou: leia o diff inteiro antes de abrir o PR, e não mande número, fonte ou resultado que você não conferiu.

## Cuidado com as palavras

O site compara **registros** de tiroteios. Registro não é o mesmo que ocorrência: uma área com mais registros pode só ter mais gente registrando. Por isso:

- diga "exposição registrada", em comparação com outras linhas;
- nunca diga "rota segura", "lugar perigoso" ou a chance de alguém ser baleado;
- escreva com respeito sobre as vítimas e os bairros. O mapa não pode servir para estigmatizar favelas.

## Dados e privacidade

- Dados brutos, pontos de tiroteios e dados de vítimas nunca entram no Git nem no site. Eles ficam em `data/`, que o Git ignora.
- A localização de quem usa o site nunca vai na URL e nunca é guardada.
- Todo dado publicado mostra a fonte e a data.

## Licença

O código usa a [licença MIT](LICENSE). Ao enviar uma contribuição, você concorda em publicá-la com essa licença. Os dados têm licenças próprias, listadas no [README](README.md#data).

Ao participar, siga também o [código de conduta](CODE_OF_CONDUCT.md).
