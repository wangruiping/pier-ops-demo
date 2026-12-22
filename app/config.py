from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .data import FIELDS, NODES, STATIONS, CITIES, ACTORS
import json


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Collect(Strict):
    key: str
    level: Literal["L1", "L2", "L3"]
    required: bool
    model_visible: bool
    retention_days: int = Field(ge=1, le=365)


class Node(Strict):
    key: str
    enabled: bool


class Policy(Strict):
    city: str
    version: str = Field(pattern=r"^[0-9A-Za-z._-]{1,30}$")
    body: str = Field(min_length=1, max_length=3000)


class Station(Strict):
    id: str
    city: str
    name: str
    open_quota: int = Field(ge=0, le=99999)
    lat: float
    lng: float


class Config(Strict):
    capacity: int = Field(ge=1, le=99999)
    fields: list[Collect]
    nodes: list[Node]
    policies: list[Policy]
    stations: list[Station]
    roles: dict[str, Literal["editor", "reviewer", "admin", "viewer"]]

    @model_validator(mode="after")
    def ensure_integrity(self):
        if sorted(f.key for f in self.fields) != sorted(FIELDS):
            raise ValueError("field set")
        for f in self.fields:
            if f.key in ("birth_ym", "health_cert") and f.level != "L3":
                raise ValueError("protected")
            if f.level == "L3" and f.model_visible:
                raise ValueError("private")
        keys = [n.key for n in self.nodes]
        if keys[:3] != NODES[:3] or sorted(keys) != sorted(NODES):
            raise ValueError("required branch")
        if not all(n.enabled for n in self.nodes[:3]):
            raise ValueError("required nodes")
        if sorted(p.city for p in self.policies) != sorted(CITIES):
            raise ValueError("city list")
        if (
            sorted(self.roles) != sorted(ACTORS)
            or self.roles.get("lead") != "admin"
            or list(self.roles.values()).count("admin") != 1
        ):
            raise ValueError("roles")
        if "reviewer" not in self.roles.values() or "editor" not in self.roles.values():
            raise ValueError("checks")

        def remove_quota(d):
            return {k: v for k, v in d.items() if k != "open_quota"}

        if [remove_quota(s.model_dump()) for s in self.stations] != [
            remove_quota(s) for s in STATIONS
        ]:
            raise ValueError("station")
        return self


class Draft(Strict):
    base_id: int
    body: Config


class SignIn(Strict):
    actor: Literal["maker", "checker", "lead", "reader"]


def wire(body, rev):
    cfg = json.loads(body) if isinstance(body, str) else json.loads(json.dumps(body))
    for field in cfg["fields"]:
        field["forbid_send_to_model"] = not field["model_visible"]
    return {
        "schema_version": "v1",
        "version": rev,
        "fields": cfg["fields"],
        "nodes": cfg["nodes"],
        "policies": cfg["policies"],
        "stations": cfg["stations"],
    }


def diff(old, new, path=""):
    if type(old) == dict and type(new) == dict:
        return [
            d
            for k in sorted(set(old) | set(new))
            for d in diff(old.get(k), new.get(k), path + "/" + k)
        ]
    if type(old) == list and type(new) == list and len(old) == len(new):
        return [
            d
            for i, (x, y) in enumerate(zip(old, new))
            for d in diff(x, y, path + "/" + str(i))
        ]
    return [] if old == new else [dict(path=path, before=old, after=new)]
