# Quickstart: Knowledge Base Sync Dashboard

## Scenario 1: View Pipeline Status
1. Navigate to `/knowledge`
2. Pipeline overview shows 4 stages (sync, extraction, embedding, KG) with status breakdown
3. Counts auto-refresh every 3 seconds

## Scenario 2: Explore Heatmap
1. Navigate to `/knowledge`
2. Scroll to heatmap section
3. See colored grid: weeks × years
4. Hover over a cell to see exact count and arXiv comparison
5. Click a sparse/empty cell to open sync panel pre-filled with that week's date range

## Scenario 3: Catch Up Sync
1. Navigate to `/knowledge`
2. Click "Catch Up" button in sync panel
3. System fetches papers from last sync date to today
4. Progress bar shows fetch progress
5. Heatmap and pipeline stats update as papers arrive

## Scenario 4: Fill a Gap via Heatmap
1. Spot an empty week on the heatmap
2. Click the empty cell
3. Sync panel shows pre-filled date range for that week
4. Click "Sync" to start fetching
5. Cell color updates once papers are downloaded

## Scenario 5: Retry Failed Papers
1. Pipeline overview shows N papers failed at extraction stage
2. Click "Retry Failed" on the extraction stage card
3. Failed papers are re-queued to pending
4. Pipeline processes them automatically

## Scenario 6: Refresh arXiv Counts
1. Click "Refresh arXiv Counts" to trigger OAI-PMH update
2. Progress shown while fetching weekly counts
3. Heatmap tooltips now show coverage percentage (your papers / total arXiv)
