# Label normalization fails on None
normalize should return an empty string for None instead of raising AttributeError.
```text
Traceback (most recent call last):
  File "/workspace/fixture/src/sample/labels.py", line 3, in normalize
    return text.strip()
AttributeError: 'NoneType' object has no attribute 'strip'
```
