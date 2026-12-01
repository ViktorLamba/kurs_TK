from typing import Annotated, Literal

from pydantic import BaseModel, Field

Order = Annotated[int, Field(ge=1, le=256)]
Probability = Annotated[float, Field(ge=0, le=1)]
Seed = Annotated[int, Field(ge=0, le=2**53 - 1)]
Algorithm = Literal["hamming", "correlation", "fwht", "soft"]
MatrixRows = Annotated[list[Annotated[list[int], Field(max_length=256)]], Field(max_length=256)]


class Factor(BaseModel):
    method: Literal["sylvester", "walsh", "paley"] = "sylvester"
    order: Order = 4


class MatrixSpec(BaseModel):
    method: Literal["sylvester", "walsh", "paley", "tensor", "custom"] = "sylvester"
    order: Order = 8
    factors: list[Factor] = Field(default_factory=list, max_length=2)
    matrix: MatrixRows | None = None


class CSVInput(BaseModel):
    csv: str = Field(max_length=300000)


class CodeSpec(MatrixSpec):
    family: Literal[
        "rows", "biorthogonal", "simplex", "rm", "hamming", "extended", "repetition", "uncoded"
    ] = "rm"


class Channel(BaseModel):
    model: Literal["manual", "fixed", "bsc", "bec", "burst", "awgn", "gilbert"] = "bsc"
    p: Probability = 0.05
    ebn0: float = Field(default=3, ge=-20, le=40)
    count: int = Field(default=1, ge=0, le=256)
    positions: list[Annotated[int, Field(ge=0, le=255)]] = Field(default_factory=list, max_length=256)
    good_to_bad: Probability = 0.03
    bad_to_good: Probability = 0.2
    bad_error: Probability = 0.6
    seed: Seed = 42


class Run(BaseModel):
    code: CodeSpec = Field(default_factory=CodeSpec)
    algorithm: Algorithm = "correlation"
    channel: Channel = Field(default_factory=Channel)
    start: float = Field(default=0, ge=-20, le=256)
    stop: float = Field(default=0.25, ge=-20, le=256)
    points: int = Field(default=6, ge=1, le=24)
    trials: int = Field(default=1000, ge=1, le=100000)
    blocks_per_message: int = Field(default=4, ge=1, le=32)
    seed: Seed = 42


class Message(BaseModel):
    code: CodeSpec = Field(default_factory=CodeSpec)
    format: Literal["bits", "text", "hex", "random", "indices"] = "text"
    message: str = Field(default="Адамар", max_length=16384)
    length: int = Field(default=32, ge=1, le=16384)
    seed: Seed = 42


class Pipeline(Message):
    channel: Channel = Field(default_factory=Channel)
    algorithm: Algorithm = "correlation"


class DecodeInput(BaseModel):
    code: CodeSpec = Field(default_factory=CodeSpec)
    received: str = Field(max_length=16000)
    format: Literal["hard", "soft"] = "hard"
    algorithm: Algorithm = "correlation"


class CompareInput(BaseModel):
    runs: list[Run] = Field(min_length=2, max_length=12)


class CodeExport(CodeSpec):
    format: Literal["csv", "txt"] = "csv"
