# MCP Server Tools Contract

Extension of existing MCP server (`src/mcp/server.py`) with research room tools.

## New MCP Tools

### Research Room Tools

#### `create_research_item`
Create a new idea, critique, proposal, result, or directive in the research room.
- **Params**: agent_id (str), item_type (str), title (str), content (str), parent_id? (str), tags? (list[str]), referenced_papers? (list[str])
- **Returns**: Created item + list of similar existing items (top-5)

#### `search_research_room`
Semantic search over research room content.
- **Params**: query (str), item_types? (list[str]), status? (str), limit? (int, default=10)
- **Returns**: List of matching research items with relevance scores

#### `get_research_thread`
Get a full discussion thread with all replies.
- **Params**: item_id (str)
- **Returns**: Root item + all descendants in tree order

#### `list_research_threads`
List root-level threads with reply counts and last activity.
- **Params**: limit? (int, default=20), sort? (str: "recent"|"active")
- **Returns**: List of thread summaries

#### `update_research_item`
Update status or tags of a research item.
- **Params**: item_id (str), status? (str), tags? (list[str])
- **Returns**: Updated item

### Experiment Tools

#### `create_experiment`
Create an experiment from a proposal research item.
- **Params**: proposal_item_id (str), hypothesis? (str), methodology? (str), config? (dict)
- **Returns**: Created experiment

#### `claim_experiment`
Claim an unclaimed experiment for execution.
- **Params**: experiment_id (str), agent_id (str)
- **Returns**: Updated experiment (state: claimed)

#### `start_experiment`
Mark a claimed experiment as in progress.
- **Params**: experiment_id (str), agent_id (str)
- **Returns**: Updated experiment (state: in_progress)

#### `complete_experiment`
Complete an experiment with results. Auto-creates a result research item.
- **Params**: experiment_id (str), agent_id (str), results_data (dict), conclusions (str)
- **Returns**: Updated experiment + auto-created result item

#### `fail_experiment`
Mark an experiment as failed.
- **Params**: experiment_id (str), agent_id (str), error (str)
- **Returns**: Updated experiment (state: failed)

#### `list_experiments`
List experiments with optional filters.
- **Params**: state? (str), agent_id? (str), limit? (int, default=20)
- **Returns**: List of experiments

#### `get_experiment_details`
Get experiment with full state history.
- **Params**: experiment_id (str)
- **Returns**: Experiment + state history log

### Observability Tools

#### `get_workspace_health`
Get detailed health status of all system components.
- **Returns**: Component-level health (database, vector store, embedding model, pipeline)

#### `get_workspace_metrics`
Get current system metrics.
- **Returns**: Pipeline stats, research room stats, agent activity stats

#### `get_activity_log`
Get recent agent activity.
- **Params**: event_type? (str), agent_id? (str), limit? (int, default=50), since? (str)
- **Returns**: List of activity events
