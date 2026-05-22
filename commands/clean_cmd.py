"""clean — (stretch) bulk terminate resources matching a tag.

WARNING — DESIGN-FOR-SAFETY
---------------------------
This is the most dangerous command in the CLI. Get the contract right:

  1. DEFAULT IS DRY-RUN. Without --apply the command MUST NOT touch resources.
     It only lists what WOULD be deleted.
  2. Even with --apply, you should consider printing a summary count first
     ("about to terminate N EC2 + M volumes — proceed?"), though for this
     starter a hard `--apply` flag is enough.
  3. Never use this with a tag you don't fully own. Reflection prompt in
     README covers the blast-radius scenario.

WHAT YOU MUST BUILD
-------------------
1. `_find_targets(tag_key, tag_val)` — return a dict like:
     {"ec2": [<instance ids in non-terminal state>],
      "volume": [<volume ids in 'available' state only>]}
   Skip terminated/shutting-down instances (already gone).
   Skip in-use volumes (can't delete while attached — would error anyway).

2. `run(args)` — call _find_targets, print the plan, then either:
     - bail with "(dry-run — pass --apply to ...)"  (default)
     - or actually terminate (when --apply)

HELPERS YOU CAN USE
-------------------
From commands._common:
  parse_kv(s) -> (k, v)

AWS APIS YOU'LL NEED
--------------------
- ec2.describe_instances() + describe_volumes() — same as list_cmd
- ec2.terminate_instances(InstanceIds=[...])
- ec2.delete_volume(VolumeId=...)  (per volume, no bulk API)

VERIFY
------
    pytest tests/test_clean.py -v
"""
import boto3

from commands._common import parse_kv


def _find_targets(tag_key, tag_val):
    """Return {"ec2": [...], "volume": [...]} matching tag in non-terminal state."""
    ec2 = boto3.client("ec2")
    targets = {"ec2": [], "volume": []}
    
    # Find EC2 instances matching tag, skip terminal states
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate():
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                state = instance["State"]["Name"]
                # Skip terminated/shutting-down
                if state in ("terminated", "shutting-down"):
                    continue
                
                # Check tags
                tags = {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
                if tags.get(tag_key) == tag_val:
                    targets["ec2"].append(instance["InstanceId"])
    
    # Find EBS volumes matching tag, skip in-use
    paginator = ec2.get_paginator("describe_volumes")
    for page in paginator.paginate():
        for volume in page["Volumes"]:
            state = volume["State"]
            # Skip in-use volumes
            if state == "in-use":
                continue
            
            # Check tags
            tags = {tag["Key"]: tag["Value"] for tag in volume.get("Tags", [])}
            if tags.get(tag_key) == tag_val:
                targets["volume"].append(volume["VolumeId"])
    
    return targets


def run(args):
    """Entry point.

    Args set by argparse:
        args.tag    — "key=value" string (REQUIRED)
        args.apply  — bool, must be True to actually delete (default False = dry-run)
    """
    # Parse the tag
    tag_key, tag_val = parse_kv(args.tag)
    
    # Find targets
    targets = _find_targets(tag_key, tag_val)
    total = len(targets["ec2"]) + len(targets["volume"])
    
    if total == 0:
        print("Nothing to clean.")
        return
    
    # Print plan
    print(f"Found {len(targets['ec2'])} EC2 + {len(targets['volume'])} volumes matching {tag_key}={tag_val}")
    if targets["ec2"]:
        print(f"  EC2: {', '.join(targets['ec2'][:5])}" + ("..." if len(targets["ec2"]) > 5 else ""))
    if targets["volume"]:
        print(f"  Volumes: {', '.join(targets['volume'][:5])}" + ("..." if len(targets["volume"]) > 5 else ""))
    
    if not args.apply:
        print("(dry-run — pass --apply to actually delete)")
        return
    
    # Actually delete
    ec2 = boto3.client("ec2")
    for iid in targets["ec2"]:
        ec2.terminate_instances(InstanceIds=[iid])
    for vid in targets["volume"]:
        ec2.delete_volume(VolumeId=vid)
    
    print(f"Terminated {len(targets['ec2'])} EC2 + {len(targets['volume'])} volumes")
