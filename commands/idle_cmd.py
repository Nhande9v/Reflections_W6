"""idle — (stretch) find idle EC2 instances by N-hour CPU average.

WHAT YOU MUST BUILD
-------------------
A script that:
  1. Iterates running EC2 instances (skip ones tagged `keep=true`)
  2. For each, queries CloudWatch CPUUtilization average over last N hours
  3. Marks as IDLE if avg < threshold
  4. Prints per-instance status + final idle list

AWS APIS YOU'LL NEED
--------------------
cw = boto3.client("cloudwatch")
cw.get_metric_statistics(
    Namespace="AWS/EC2",
    MetricName="CPUUtilization",
    Dimensions=[{"Name": "InstanceId", "Value": iid}],
    StartTime=<datetime>, EndTime=<datetime>,
    Period=3600,            # 1-hour buckets
    Statistics=["Average"],
)
Response: resp["Datapoints"] is a list of dicts with "Average" key.

NOTE: CloudWatch metrics start populating ~5 min after instance launch. New
instances (< 1h running) typically return zero Datapoints — handle that as
"NO DATA", not as idle.

EXPECTED OUTPUT FORMAT
----------------------
    Scanning running EC2 (excluding keep=true) — threshold 5.0% over 24h:
    ------------------------------------------------------------------------------
      i-0abc123def456789a   t3.micro     cpu_24h= 1.20%  <- IDLE
      i-0bbb456ef789012345   t3.small     cpu_24h=42.50%
      i-0ccc789f0123456789   t3.nano      cpu_24h=NO DATA
    ------------------------------------------------------------------------------

    Idle: 1 instance(s): ['i-0abc123def456789a']
    Tip: combo with terminate →  ./costctl.py terminate ec2 --id <id>

VERIFY MANUALLY (no test file for this command)
-----------------------------------------------
    ./costctl.py idle --threshold 5 --hours 24

If nothing idle in your account, lower threshold to e.g. 50 to test the
path: `./costctl.py idle --threshold 50 --hours 1`.

COMBO IDEA FOR W6 EVIDENCE PACK
-------------------------------
1. Run `idle` to find waste
2. `terminate` the idle instances
3. Run `cost --tag Application=<your-app>` 24h later
4. Document the delta in your evidence pack
"""
import boto3
from datetime import datetime, timedelta, timezone
from statistics import mean


def _avg_cpu(cw, instance_id, hours):
    """Return average CPU% over last N hours, or None if no datapoints."""
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=hours)
    
    response = cw.get_metric_statistics(
        Namespace="AWS/EC2",
        MetricName="CPUUtilization",
        Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        StartTime=start_time,
        EndTime=end_time,
        Period=3600,  # 1-hour buckets
        Statistics=["Average"],
    )
    
    datapoints = response.get("Datapoints", [])
    if not datapoints:
        return None  # NO DATA
    
    # Average of all hourly averages
    return mean(dp["Average"] for dp in datapoints)


def run(args):
    """Entry point.

    Args set by argparse:
        args.threshold  — float, default 5.0 (% CPU)
        args.hours      — int, default 24
    """
    threshold = args.threshold
    hours = args.hours
    
    ec2 = boto3.client("ec2")
    cw = boto3.client("cloudwatch")
    
    # Collect running instances (skip keep=true)
    instances = []
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate(
        Filters=[{"Name": "instance-state-name", "Values": ["running"]}]
    ):
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                tags = {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
                # Skip if tagged keep=true
                if tags.get("keep") == "true":
                    continue
                instances.append(instance)
    
    # Print header
    print(f"Scanning running EC2 (excluding keep=true) — threshold {threshold}% over {hours}h:")
    print("-" * 78)
    
    # Query CPU for each and collect idle ones
    idle_list = []
    for instance in instances:
        iid = instance["InstanceId"]
        itype = instance["InstanceType"]
        cpu_avg = _avg_cpu(cw, iid, hours)
        
        if cpu_avg is None:
            status = "NO DATA"
            is_idle = False
        else:
            status = f"{cpu_avg:.2f}%"
            is_idle = cpu_avg < threshold
        
        # Mark idle
        idle_mark = "<- IDLE" if is_idle else ""
        print(f"  {iid:<30} {itype:<15} cpu_{hours}h={status:>7}  {idle_mark}")
        
        if is_idle:
            idle_list.append(iid)
    
    # Print footer
    print("-" * 78)
    if idle_list:
        print(f"\nIdle: {len(idle_list)} instance(s): {idle_list}")
        print("Tip: combo with terminate →  ./costctl.py terminate ec2 --id <id>")
    else:
        print("\nNo idle instances found.")
