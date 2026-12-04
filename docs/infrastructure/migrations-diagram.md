# Fluxo de migrations no DevOps

```mermaid
flowchart TD
    A[Iniciar etapa de migration] --> B{CI de migrations aprovada}
    B -->|Nao| X[Abortar migration]
    B -->|Sim| C[Serializar deploy e obter advisory lock]
    C --> D[Sincronizar dependencias]
    D --> E[Registrar revisao Alembic atual]
    E --> F[Criar dump pre migration]
    F --> G[Restaurar dump em PostgreSQL isolado]
    G --> H{Revisao restaurada confere}
    H -->|Nao| X
    H -->|Sim| I[Executar alembic upgrade head]
    I --> J{Upgrade concluido}
    J -->|Nao| X
    J -->|Sim| K{Banco esta na unica Alembic head}
    K -->|Nao| X
    K -->|Sim| L[Manter sete dumps pre migration mais recentes]
    L --> M[Migration concluida]

    X --> N[Registrar falha e nao iniciar job do backend]
```
