import time
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from src.policy.pipeline import DLPPipeline
from src.policy.engine import ACTIONS


def main():
    manifest = pd.read_csv('data/synthetic/manifest.csv')
    validation = manifest[manifest['split'] == 'val']
    pipeline = DLPPipeline()
    rows = []
    start = time.perf_counter()
    for i, row in enumerate(validation.itertuples(), 1):
        # Inspect once, then re-evaluate the same signals for both contexts.
        from src.policy.engine import decide
        result = pipeline.inspect(row.path, {'destination': 'internal', 'role': 'employee'})
        for destination in ('internal', 'external'):
            decision = decide(result['classification'], result['entity_counts'],
                              result['screen_detection'], {'destination': destination, 'role': 'employee'},
                              pipeline.policy, result['analysis_errors'])
            rows.append({'source_id': row.source_id, 'label': row.label, 'destination': destination,
                         'action': decision['action'], 'risk_score': decision['risk_score'],
                         'analysis_error': bool(decision['analysis_errors']),
                         'processing_seconds': result['processing_seconds']})
        print(f'[{i}/{len(validation)}] {row.label} processed', flush=True)
    df = pd.DataFrame(rows)
    metrics = Path('results/metrics'); metrics.mkdir(parents=True, exist_ok=True)
    screenshots = Path('results/screenshots'); screenshots.mkdir(parents=True, exist_ok=True)
    df.to_csv(metrics / 'policy_decisions.csv', index=False)
    table = pd.crosstab([df['destination'], df['label']], df['action']).reindex(columns=ACTIONS, fill_value=0)
    table.to_csv(metrics / 'policy_summary.csv')
    print('\n=== DECISION DISTRIBUTION ===')
    print(table.to_string())
    external = df[df.destination == 'external']
    sensitive = external[external.label != 'neutral']
    neutral = external[external.label == 'neutral']
    restricted = ['QUARANTINE', 'BLOCK']
    print(f'\nExternal sensitive restricted: {sensitive.action.isin(restricted).sum()}/{len(sensitive)}')
    print(f'External neutral restricted: {neutral.action.isin(restricted).sum()}/{len(neutral)}')
    internal = df[df.destination == 'internal']
    print(f'Images with analysis errors: {internal.analysis_error.sum()}/{len(internal)}')
    print(f'Average inspection time: {internal.processing_seconds.mean():.3f} s')
    print(f'P95 inspection time: {internal.processing_seconds.quantile(.95):.3f} s')
    print(f'Total evaluation time: {time.perf_counter()-start:.2f} s')
    ax = table.plot.bar(stacked=True, figsize=(12, 6), color=['#36854a', '#d4a017', '#d97826', '#b63a3a'])
    ax.set_title('DLP decisions by class and destination - validation')
    ax.set_ylabel('Images'); ax.set_xlabel('Destination / true class')
    ax.legend(title='Action'); plt.xticks(rotation=30, ha='right'); plt.tight_layout()
    plt.savefig(screenshots / '05_policy_distribution.png', dpi=150); plt.close()


if __name__ == '__main__':
    main()
