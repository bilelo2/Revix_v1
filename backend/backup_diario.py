"""Execute pelo Agendador de Tarefas do Windows (não requer servidor online)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'legacy'))
from backup_manager import BACKUP_DIR, backup_global

if __name__ == '__main__':
    try:
        # Tarefa agendada local: operação de plataforma, não de admin de oficina.
        for record in backup_global(platform_admin=True):
            print('Backup criado:', record['arquivo'], record['tamanho'], 'bytes')
        print('Destino:', BACKUP_DIR)
    except Exception as exc:
        print('ERRO: backup não foi concluído:', exc, file=sys.stderr)
        sys.exit(1)
