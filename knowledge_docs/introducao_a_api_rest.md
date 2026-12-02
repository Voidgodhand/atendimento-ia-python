# Introducao a APIs REST

Uma API REST disponibiliza recursos por meio de uma interface HTTP. Clientes
fazem requisicoes a rotas identificadas por URLs e recebem respostas, em geral
representadas em JSON.

Metodos HTTP comuns incluem GET para consultar um recurso, POST para criar um
recurso, PUT ou PATCH para atualizar e DELETE para remover. O significado exato
de cada operacao depende do contrato publicado pela API.

Codigos de status ajudam o cliente a interpretar o resultado. Por exemplo,
200 indica sucesso, 201 indica criacao, 400 representa uma requisicao invalida,
404 indica que o recurso nao foi encontrado e 500 sinaliza uma falha interna.

Uma API bem documentada descreve rotas, metodos, campos de entrada, respostas
possiveis e requisitos de autenticacao. O cliente deve validar erros HTTP e nao
presumir que toda resposta representa sucesso.
