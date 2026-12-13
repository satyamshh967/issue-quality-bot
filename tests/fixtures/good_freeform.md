Since upgrading to v3.2.0 the export button produces an empty CSV.

To reproduce:
1. Open any project with at least one row
2. Click Export → CSV

I expected a CSV with all rows, but I get a file with only the header line.

Tested on macOS 14 with Firefox 121.

Console output:

```
Uncaught TypeError: Cannot read properties of undefined (reading 'map')
    at exportRows (export.js:88:17)
```
