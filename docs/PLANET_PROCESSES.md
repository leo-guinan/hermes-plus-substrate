# Planet processes

A planet process is a local clock plus a receipt contract.

Required fields:

- process id
- planet id
- cadence
- expected outputs
- freshness SLA
- sensor checks

The first implementation only checks local files. That is enough. Most production failures are boring before they are profound.
