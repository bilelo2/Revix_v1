"""Execute pelo Agendador de Tarefas do Windows (não requer servidor online)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'legacy'))
from backup_manager import BACKUP_DIR, backup_now

if __name__ == '__main__':
    try:
        for record in backup_now():
            print('Backup criado:', record['arquivo'], record['tamanho'], 'bytes')
        print('Destino:', BACKUP_DIR)
    except Exception as exc:
        print('ERRO: backup não foi concluído:', exc, file=sys.stderr)
        sys.exit(1)
