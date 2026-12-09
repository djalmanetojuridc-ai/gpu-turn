# gpu-turn

**Uma placa de vídeo, vários processos, um de cada vez.** [English](README.md)

Vários terminais, scripts ou agentes de IA usam a mesma placa. Dois trabalhos pesados começam juntos, a memória de vídeo acaba e um deles cai no meio. O `gpu-turn` faz um esperar o outro.

![Três trabalhos na mesma placa](docs/demo.png)

- Sem servidor e sem dependências: só Python 3.11 ou mais novo.
- Atende na ordem de chegada.
- Se um trabalho cai, a vez passa para o próximo.
- Também pode esperar a memória de vídeo ficar livre (`--vram`, com `nvidia-smi`).

## Instalar e usar

Na pasta do repositório:

```
pip install .
gpu-turn run --name transcrever --vram 1500 -- python transcrever.py video.mp4
gpu-turn status
```

Em Python:

```python
import gpu_turn

with gpu_turn.hold("transcrever", vram=1500):
    rodar_modelo()
```

Opções, funcionamento e limites estão no [README em inglês](README.md). Licença MIT.
