"""Fixed-connectivity mesh relocation fixture and revision digests."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .canonical import sha256_digest
from .rational import parse_q


def _validate_mesh(mesh: dict[str, Any]) -> None:
    node_ids = mesh.get("node_ids")
    coordinates = mesh.get("coordinates")
    elements = mesh.get("elements")
    if not isinstance(node_ids, list) or not node_ids or len(set(node_ids)) != len(node_ids):
        raise ValueError("node_ids must be a nonempty list of unique identifiers")
    if not isinstance(coordinates, dict) or set(coordinates) != set(node_ids):
        raise ValueError("coordinates must define every node exactly once")
    dimension = None
    for node_id in node_ids:
        point = coordinates[node_id]
        if not isinstance(point, list) or not point:
            raise ValueError(f"coordinate for {node_id} must be a nonempty rational vector")
        if dimension is None:
            dimension = len(point)
        if len(point) != dimension:
            raise ValueError("all mesh coordinates must have the same dimension")
        for coordinate in point:
            parse_q(coordinate)
    if not isinstance(elements, list) or not elements:
        raise ValueError("elements must be a nonempty list")
    element_ids = set()
    for element in elements:
        if not isinstance(element, dict):
            raise ValueError("each element must be an object")
        element_id = element.get("element_id")
        connectivity = element.get("connectivity")
        if not isinstance(element_id, str) or not element_id or element_id in element_ids:
            raise ValueError("element identifiers must be unique nonempty strings")
        element_ids.add(element_id)
        if not isinstance(connectivity, list) or len(connectivity) < 2:
            raise ValueError(f"element {element_id} has invalid connectivity")
        if any(node_id not in node_ids for node_id in connectivity):
            raise ValueError(f"element {element_id} references an unknown node")
        if not isinstance(element.get("type"), str) or not element["type"]:
            raise ValueError(f"element {element_id} has no element type")


def relocate_mesh(mesh: dict[str, Any], new_coordinates: dict[str, list[str]]) -> dict[str, Any]:
    """Change node positions only; node IDs, element IDs, and connectivity are immutable."""
    _validate_mesh(mesh)
    if set(new_coordinates) != set(mesh["node_ids"]):
        raise ValueError("relocation must provide exactly the existing node identifiers")
    updated = deepcopy(mesh)
    updated["coordinates"] = deepcopy(new_coordinates)
    _validate_mesh(updated)
    return updated


def mesh_component_digests(mesh: dict[str, Any]) -> dict[str, str]:
    """Return distinct topology, geometry, and aggregate mesh digests."""
    _validate_mesh(mesh)
    topology = {
        "node_ids": mesh["node_ids"],
        "elements": mesh["elements"],
    }
    geometry = {
        "coordinates": [
            {"node_id": node_id, "coordinates": mesh["coordinates"][node_id]}
            for node_id in mesh["node_ids"]
        ]
    }
    topology_digest = sha256_digest(topology)
    geometry_digest = sha256_digest(geometry)
    state_digest = sha256_digest({
        "topology_digest": topology_digest,
        "geometry_digest": geometry_digest,
    })
    return {
        "mesh_topology": topology_digest,
        "mesh_geometry": geometry_digest,
        "mesh_state": state_digest,
    }


def check_1d_mesh_admissibility(mesh: dict[str, Any]) -> tuple[bool, str]:
    """Independently check positive 1D element orientation and nonzero length."""
    try:
        _validate_mesh(mesh)
        if any(len(mesh["coordinates"][node_id]) != 1 for node_id in mesh["node_ids"]):
            return False, "T02 1D checker requires scalar node coordinates"
        coordinates = {
            node_id: parse_q(mesh["coordinates"][node_id][0])
            for node_id in mesh["node_ids"]
        }
        for element in mesh["elements"]:
            if element["type"] != "line2" or len(element["connectivity"]) != 2:
                return False, "unsupported element type or connectivity for T02"
            x0, x1 = (coordinates[node] for node in element["connectivity"])
            if x1 <= x0:
                return False, f"element {element['element_id']} has nonpositive 1D Jacobian"
        return True, "all realized 1D element Jacobians are strictly positive"
    except (KeyError, TypeError, ValueError) as exc:
        return False, f"mesh is malformed or inadmissible: {exc}"
