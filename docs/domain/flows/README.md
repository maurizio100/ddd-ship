# Domain flows

A domain flow plays one business process through, step by step, across the bounded contexts: which
messages go where, and how the states of what they create change. It adds no rules of its own:
every message is a row in the context files' communication tables, and every rule it shows is
quoted from a context's business decisions. Each flow is a JSON file in this folder; open one below
to click through it.

| Flow | What it shows | Scenarios |
|---|---|---|
| [Voyage between two Harbors](viewer.md#voyage-between-harbors) | A ship prepared and Released at Tortuga, its Arrival at Port Royal, and the end of its voyage back at Tortuga | Sails and arrives · Events delivered twice · Back before the news |
| [Delivery](viewer.md#delivery) | An Incoming Ship unloaded or refused, its Delivery Price paid, and its Earnings carried home | Unloaded away from home · Unloaded at its Home Harbor · Savings fall short · Refused away from home · Refused at its Home Harbor |
| [Imprisonment](viewer.md#imprisonment) | The Coast Guard imprisoning a ship that carries Contraband too often, the Confiscation, and the Fine that frees it | Imprisoned away from home, Fine paid · Imprisoned at its Home Harbor · The ship escapes · Fine refused |
| [Hiring and Dismissing Crew](viewer.md#hiring-and-dismissing-crew) | A Recruit Hired onto a ship for the Hiring Fee, and dismissed for half of it back | Hired, then dismissed · Hire refused, Savings fall short · Dismiss refused away from home |

## Integration flows

How one component talks to a foreign system, step by step, quoted from the component's doc about
that integration. Each file lives beside that doc.

| Flow | What it shows | Scenarios |
|---|---|---|
| [Events between the Harbors: outbox and inbox](viewer.md#services/ship-backend/outbox-and-inbox) | ship-backend's outbox row, published by Debezium to Kafka, taken in once through the receiving Harbor's inbox | Published and consumed · Delivered twice · Change rolled back · Kafka Connect down · Record cannot be read |
