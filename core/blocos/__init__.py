"""Seis blocos da Viviane. O assistente só entra por aqui.

1. Interação humana lê a frase.
2. Banco devolve o que ela já guardou.
3. Inteligência decide o que ainda não está no banco.
4. Ações executam no PC, na TV e na rede.
5. Busca pesquisa na memória e na internet.
6. Aprendizagem grava a frase, a ação e os parâmetros.
"""

from core.blocos.orquestrador import atender

__all__ = ["atender"]
