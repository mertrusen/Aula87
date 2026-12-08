"""Aula87: AULA F87 için ışık uygulaması."""
import os as _os

# numpy'nin OpenBLAS'ı her çekirdek için bellek ayırır (16 iş parçacığında ~490 MB özel bellek, numpy'yi yükler
# yüklemez). Bizim diziler küçük (87 tuş): tek iş parçacığı yeter, bellek ~17 MB'a iner. numpy'den önce ayarlanmalı.
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    _os.environ.setdefault(_var, "1")

__version__ = "1.1.0"
