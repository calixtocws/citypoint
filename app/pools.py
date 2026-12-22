import ipaddress
from . import db
SPECIAL_SUBNETS = ["10.10.98.0/23","10.10.100.0/24","10.10.101.0/24","10.10.102.0/24","10.10.103.0/24","10.10.104.0/24","10.10.105.0/24","10.10.112.0/20","10.10.128.0/22"]
def first_usable(cidr): return str(next(ipaddress.ip_network(cidr, strict=False).hosts()))
def mask(cidr): return str(ipaddress.ip_network(cidr, strict=False).netmask)
def generated_subnets():
    out=list(SPECIAL_SUBNETS)
    for third in range(106,111):
        for fourth in range(0,225,32): out.append(f"10.10.{third}.{fourth}/27")
    return out
def sync_vlans_from_fortigate():
    """Add every VLAN ID seen on cached FortiGate interfaces to the VLAN pool."""
    db.execute("INSERT IGNORE INTO vlans(vlan_id,status) SELECT DISTINCT vlan_id,'available' FROM fortigate_interfaces WHERE vlan_id IS NOT NULL AND vlan_id>0")
def sync_subnets_from_fortigate():
    """Add subnets of customer VLAN interfaces on the FortiGate to the subnet pool.
    Skips non-VLAN interfaces (WAN, mgmt, fortilink, ports) and infrastructure VLANs."""
    for r in db.rows(
        "SELECT DISTINCT cidr, gateway FROM fortigate_interfaces "
        "WHERE cidr IS NOT NULL AND cidr<>'' AND vlan_id > 0 "
        "AND vlan_id NOT BETWEEN 191 AND 199 AND vlan_id <> 900"
    ):
        try:
            net = ipaddress.ip_network(r["cidr"], strict=False)
        except ValueError:
            continue
        if net.version != 4 or not 16 <= net.prefixlen <= 30:
            continue
        db.execute(
            "INSERT IGNORE INTO subnets(cidr,gateway,mask,status) VALUES (?, ?, ?, 'available')",
            (str(net), r["gateway"] or first_usable(str(net)), str(net.netmask)),
        )
def initialize_pools():
    for vlan in list(range(190,200))+list(range(300,351)):
        db.execute("INSERT IGNORE INTO vlans(vlan_id,status) VALUES (?, 'available')", (vlan,))
    sync_vlans_from_fortigate()
    sync_subnets_from_fortigate()
    for cidr in generated_subnets():
        db.execute("INSERT IGNORE INTO subnets(cidr,gateway,mask,status) VALUES (?, ?, ?, 'available')", (cidr, first_usable(cidr), mask(cidr)))
def refresh_statuses():

    db.execute("UPDATE booths SET status='available'")
    db.execute("UPDATE vlans SET status='available'")
    db.execute("UPDATE subnets SET status='available'")

    db.execute(
        """
        UPDATE booths SET status='used'
        WHERE booth_group IN (
            SELECT DISTINCT booth_group FROM customers
            WHERE status='active' AND booth_group IS NOT NULL AND booth_group<>''
        )
        """
    )
    db.execute(
        """
        UPDATE vlans SET status='used'
        WHERE vlan_id IN (
            SELECT DISTINCT vlan_id FROM customers
            WHERE status='active' AND vlan_id IS NOT NULL AND vlan_id<>0
        )
        """
    )
    db.execute(
        """
        UPDATE subnets SET status='used'
        WHERE cidr IN (
            SELECT DISTINCT subnet_cidr FROM customers
            WHERE status='active' AND subnet_cidr IS NOT NULL AND subnet_cidr<>''
        )
        """
    )

    #
    # Reserved infrastructure VLANs
    #
    db.execute(
        """
        UPDATE vlans
        SET status='infrastructure'
        WHERE vlan_id BETWEEN 191 AND 199
           OR vlan_id = 900
        """
    )
