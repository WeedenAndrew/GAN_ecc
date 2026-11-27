# Clamp ignores the lower bound
The lower bound is inclusive. Values below it should return the lower bound.
```python
from sample.labels import clamp
assert clamp(-1, 0, 9) == 0
```
