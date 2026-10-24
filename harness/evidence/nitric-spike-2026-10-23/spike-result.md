# Nitric pytest spike — PASS

2026-10-23 23:00 · Windows-11-10.0.26200-SP0 · runner python 3.14.6

| step | status | detail |
|---|---|---|
| 1 python 3.11-3.13 | ok | py -3.13 |
| 2 nitric CLI | ok | 1.61.1 |
| 2 docker engine | ok | server 29.6.2 (nitric start pulls postgres:17.6 on first run) |
| 3 venv + SDK | ok | python, nitric, pytest = 3.13.7 1.2.4 9.1.1 |
| 4 nitric.yaml | ok | start: C:/Users/andre/Desktop/projects/GAN_ecc/harness/spikes/nitric-pytest/.venv-spike/Scripts/python.exe $SERVICE_PATH |
| 5 nitric start + service | ok | service got SERVICE_ADDRESS=localhost:50501 in 63s |
| 6 pytest inside nitric | ok | exit 0; 8 tests, 0 failed, 0 errors, 0 skipped |

## Findings (facts for custom_Database and the gate profile)

```json
{
  "get_after_delete_raises": "nitric.exception.NotFoundException",
  "get_missing_raises": "nitric.exception.NotFoundException",
  "plain_string_value": "rejected: AttributeError",
  "typed_round_trip": {
    "sent": {
      "s": "x",
      "n": 1.5,
      "i": 7,
      "b": true,
      "none": null,
      "list": [
        1,
        "a"
      ],
      "obj": {
        "deep": [
          0
        ]
      }
    },
    "got": {
      "i": 7.0,
      "n": 1.5,
      "none": null,
      "list": [
        1.0,
        "a"
      ],
      "obj": {
        "deep": [
          0.0
        ]
      },
      "b": true,
      "s": "x"
    }
  },
  "ints_come_back_as": "float",
  "service_address": "localhost:50501"
}
```

## Last 40 lines of `nitric start`

```
 nitric  start

Local cloud started successfully
found 1 services in project
nitric-pytest-spike_services-run_tests [Running]: started service services\run_tests.pynitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: .nitric-pytest-spike_services-run_tests [Running]: 
nitric-pytest-spike_services-run_tests [Running]: ============================== warnings summary ===============================nitric-pytest-spike_services-run_tests [Running]: 
nitric-pytest-spike_services-run_tests [Running]: <frozen importlib._bootstrap>:488nitric-pytest-spike_services-run_tests [Running]: 
  <frozen importlib._bootstrap>:488: DeprecationWarning: Type google._upb._message.MessageMapContainer uses PyType_Spec with a metaclass that has custom tp_new. This is deprecated and will no longer be allowed in Python 3.14.nitric-pytest-spike_services-run_tests [Running]: 

nitric-pytest-spike_services-run_tests [Running]: <frozen importlib._bootstrap>:488nitric-pytest-spike_services-run_tests [Running]: 
  <frozen importlib._bootstrap>:488: DeprecationWarning: Type google._upb._message.ScalarMapContainer uses PyType_Spec with a metaclass that has custom tp_new. This is deprecated and will no longer be allowed in Python 3.14.

nitric-pytest-spike_services-run_tests [Running]: .venv-spike\Lib\site-packages\google\protobuf\internal\well_known_types.py:93nitric-pytest-spike_services-run_tests [Running]: 
  C:\Users\andre\Desktop\projects\GAN_ecc\harness\spikes\nitric-pytest\.venv-spike\Lib\site-packages\google\protobuf\internal\well_known_types.py:93: DeprecationWarning: datetime.datetime.utcfromtimestamp() is deprecated and scheduled for removal in a future version. Use timezone-aware objects to represent datetimes in UTC: datetime.datetime.fromtimestamp(timestamp, datetime.UTC).
    _EPOCH_DATETIME_NAIVE = datetime.datetime.utcfromtimestamp(0)
nitric-pytest-spike_services-run_tests [Running]: 
nitric-pytest-spike_services-run_tests [Running]: .venv-spike\Lib\site-packages\grpclib\client.py:682nitric-pytest-spike_services-run_tests [Running]: 
nitric-pytest-spike_services-run_tests [Running]:   C:\Users\andre\Desktop\projects\GAN_ecc\harness\spikes\nitric-pytest\.venv-spike\Lib\site-packages\grpclib\client.py:682: DeprecationWarning: There is no current event loop
    self._loop = loop or asyncio.get_event_loop()

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
8 passed, 4 warnings in 4.83s
nitric-pytest-spike_services-run_tests [Running]: WARNING: The Nitric application was not started. If you intended to start the application, call Nitric.run() before exiting.
nitric-pytest-spike_services-run_tests [Error]: 
```