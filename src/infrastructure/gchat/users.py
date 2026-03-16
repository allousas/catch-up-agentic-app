"""Google People API user name resolution."""

import logging

from googleapiclient.discovery import build

from src.infrastructure.gchat.auth import get_credentials

logger = logging.getLogger(__name__)


def resolve_user_names(user_ids: set[str]) -> dict[str, str]:
    """Batch-resolve user IDs to display names via the People API directory.

    Args:
        user_ids: Set of user resource names like "users/123456".

    Returns:
        Mapping of user resource name -> display name.
    """
    if not user_ids:
        return {}

    creds = get_credentials()
    names_map: dict[str, str] = {}
    people_service = build("people", "v1", credentials=creds, cache_discovery=False)

    # People API getBatchGet accepts up to 200 resource names per call
    id_list = list(user_ids)
    for i in range(0, len(id_list), 200):
        batch = id_list[i : i + 200]
        resource_names = [uid.replace("users/", "people/") for uid in batch]
        try:
            resp = (
                people_service.people()
                .getBatchGet(
                    resourceNames=resource_names,
                    personFields="names",
                    sources=["READ_SOURCE_TYPE_PROFILE"],
                )
                .execute()
            )
            for person_resp in resp.get("responses", []):
                person = person_resp.get("person", {})
                resource_name = person.get("resourceName", "")
                names_list = person.get("names", [])
                if resource_name and names_list:
                    display = names_list[0].get("displayName", "")
                    if display:
                        user_key = resource_name.replace("people/", "users/")
                        names_map[user_key] = display
        except Exception:
            logger.debug("Could not resolve user names for batch starting at %d", i, exc_info=True)

    return names_map
