### Describe the bug

The CLI exits immediately when I pass `--config` with a relative path.

### Steps to reproduce

1. Create `./conf/app.toml`
2. Run `mytool --config ./conf/app.toml`
3. Watch the process exit

### Expected behavior

The tool loads the config file and starts normally.

### Actual behavior

It prints an error and exits with code 1.

### Environment

- mytool 2.4.1
- Ubuntu 22.04
- Python 3.11.6

### Relevant log output

```shell
Traceback (most recent call last):
  File "/usr/lib/mytool/cli.py", line 42, in main
FileNotFoundError: [Errno 2] No such file or directory: 'conf/app.toml'
```
