# pacote de testes (needed for `python -m unittest discover -t .`)
# Sem rede nos testes: os mapas de rota nao vao buscar tiles do HaulMP
# (o guard BRS_SEM_REDE desliga o TileCache da AppWindow).
import os
os.environ.setdefault("BRS_SEM_REDE", "1")
