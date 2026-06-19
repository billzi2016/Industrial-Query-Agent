"""HDF5 embedding 保存模块。"""

from pathlib import Path

import h5py
import numpy as np

from rag.config import load_config


def save_embeddings(path: Path, embeddings: list[list[float]], chunk_ids: list[int]) -> None:
    """使用 h5py dataset 参数 gzip 压缩保存 embedding。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    cfg = load_config()["hdf5"]
    matrix = np.asarray(embeddings, dtype="float32")
    with h5py.File(path, "w") as h5:
        h5.create_dataset("embeddings", data=matrix, compression=cfg["compression"], compression_opts=int(cfg["compression_opts"]))
        h5.create_dataset("chunk_ids", data=np.asarray(chunk_ids, dtype="int64"))
        h5.attrs["dimension"] = matrix.shape[1] if matrix.size else 0
