# MOLUE in Cisco Packet Tracer: the design

The network MOLUE would run on, designed and built in Cisco Packet Tracer 8.2.2: the depot at Oshodi,
the bus, three roadside receivers and six schools, with addressing, VLANs, wireless, routing and
security. The built model is [molue.pkt](molue.pkt); this document explains it and lists every setting.

![The network in Packet Tracer, with the bus on the depot's Wi-Fi](screenshots/1_topology.png)

**To open it:** open `molue.pkt` in Packet Tracer 8.2 or newer and wait about a minute, until every dot is
green. PCs that asked for an address too early show one starting with 169.254; type `ipconfig /renew`
in their *Command Prompt*. Every password in the model (the router user `admin`, `enable`, and the FTP
users) is `molue-demo-2026`. It is published on purpose, because this is a model: never use it, or the Wi-Fi
passphrases below, on real equipment.

**Two files, one network.** `molue.pkt` is the network as a diagram. [molue-physical.pkt](molue-physical.pkt)
is the same network with the same settings, also placed on a map in Packet Tracer's *Physical* view
(section 8.4).

**What it is for.** The simulator and the network version show the scheduling and the protocol.
This shows the other half a networking reviewer looks for: that the network could be built with
standard equipment, addressed sensibly, and locked down.

**What Packet Tracer cannot show, said plainly.** Packet Tracer has no delay-tolerant networking:
it cannot hold files on the bus and pass them on automatically, schedule them, or sign them. In this
model **you** carry a file by hand: download it at the depot, "drive" the bus by switching its
Wi-Fi to the next receiver, and upload it there. That is the store-carry-forward idea, done by hand.
The automatic version is the simulator and the network version. Say so wherever you show this.

---

## 1. How MOLUE maps onto the model

| MOLUE | In Packet Tracer |
|---|---|
| Oshodi depot, where files are published | Router `OSHODI`, switch `OSHODI-SW` with VLANs, the depot server, the ministry PC |
| The bus's yard Wi-Fi at Oshodi | Access point `AP-DEPOT`, SSID `MOLUE-DEPOT`, in its own VLAN |
| The bus | `BUS`, a laptop with a wireless card |
| The bus passing a receiver | Switching the laptop's Wi-Fi to that receiver's SSID |
| A receiver on a pole | Router `RCVk`, switch, access point `AP-Rk`, and the receiver's store (a server) |
| The link from a receiver to its schools, a few km | A cable, labelled *point-to-point radio link (modelled as a cable)* |
| School 1B, fed through school 1A | Router `SCH1A` routes for both schools, as in MOLUE |
| A school's device | One PC per school |
| No internet in the villages | Each receiver and its schools form an **island** with no route to Oshodi or to each other |
| Each device's own keys | A different Wi-Fi passphrase at each site; FTP accounts per role |
| A withdrawn school (stolen device) | An access list that stops school 3B reaching its receiver's store |

---

## 2. The topology

```
                         OSHODI DEPOT (10.0.0.0/16)
   Ministry PC ──┐
   Depot server ─┤ OSHODI-SW ══trunk══ OSHODI (router-on-a-stick)
   AP-DEPOT ─────┘   VLANs 10/20/30/99
       ((( MOLUE-DEPOT )))
             :
           BUS (laptop) ...... carried by hand from site to site; no cable, no route
             :
   ((( MOLUE-R1 )))           ((( MOLUE-R2 )))            ((( MOLUE-R3 )))
   AP-R1   Store-R1           AP-R2   Store-R2            AP-R3   Store-R3
      └─ RCV1-SW ─┘              └─ RCV2-SW ─┘               └─ RCV3-SW ─┘
           │                          │                           │
         RCV1                       RCV2                        RCV3
           │ 10.1.255.0/30         │         │                 │         │
         SCH1A (router)       SCH2A-SW   SCH2B-SW         SCH3A-SW   SCH3B-SW
        │        │               │         │                 │         │
   SCH1A-SW  SCH1B-SW         PC-2A     PC-2B             PC-3A     PC-3B
       │        │
     PC-1A    PC-1B

   Island 1: 10.1.0.0/16     Island 2: 10.2.0.0/16      Island 3: 10.3.0.0/16
```

Lay it out left to right in the logical view, the same way as the road: Oshodi on the left,
receiver 1 (km 161), receiver 2 (km 169), receiver 3 (km 215) towards Ogbomoso on the right. Put a
text note on each island: *Receiver 1, km 161: no internet*.

---

## 3. Devices

Use Packet Tracer 8.2 or newer (free with a Cisco Networking Academy account, from
netacad.com).

| Name | Packet Tracer model | Where |
|---|---|---|
| `OSHODI` | 1941 router | Depot |
| `OSHODI-SW` | 2960-24TT switch | Depot |
| `DEPOT-SRV` | Server-PT | Depot |
| `MINISTRY-PC` | PC-PT | Depot |
| `AP-DEPOT` | AccessPoint-PT-N | Depot |
| `BUS` | Laptop-PT, with its card swapped for **WPC300N** (wireless) | Moves |
| `RCV1`, `RCV2`, `RCV3` | 2911 router (three Gigabit ports) | Each receiver |
| `RCV1-SW`, `RCV2-SW`, `RCV3-SW` | 2960-24TT switch | Each receiver |
| `AP-R1`, `AP-R2`, `AP-R3` | AccessPoint-PT-N | Each receiver |
| `STORE-R1`, `STORE-R2`, `STORE-R3` | Server-PT | Each receiver |
| `SCH1A` | 2911 router | School 1A |
| `SCH1A-SW` … `SCH3B-SW` | 2960-24TT switch, one per school (6) | Schools |
| `PC-1A` … `PC-3B` | PC-PT, one per school (6) | Schools |

31 devices in all.

**Swapping the laptop's card:** click `BUS` → *Physical* tab → press the power button → drag the
module out of the side slot → drag **WPC300N** from the list into it → power on.

---

## 4. Cabling

Copper straight-through everywhere (Packet Tracer's automatic cable also works).

| From | Port | To | Port |
|---|---|---|---|
| OSHODI | G0/0 | OSHODI-SW | G0/1 (trunk) |
| MINISTRY-PC | Fa0 | OSHODI-SW | Fa0/1 |
| DEPOT-SRV | Fa0 | OSHODI-SW | Fa0/5 |
| AP-DEPOT | Port 0 | OSHODI-SW | Fa0/9 |
| RCVk | G0/0 | RCVk-SW | G0/1 |
| AP-Rk | Port 0 | RCVk-SW | Fa0/1 |
| STORE-Rk | Fa0 | RCVk-SW | Fa0/2 |
| RCV1 | G0/1 | SCH1A | G0/0 |
| SCH1A | G0/1 | SCH1A-SW | G0/1 |
| SCH1A | G0/2 | SCH1B-SW | G0/1 |
| RCV2 | G0/1 | SCH2A-SW | G0/1 |
| RCV2 | G0/2 | SCH2B-SW | G0/1 |
| RCV3 | G0/1 | SCH3A-SW | G0/1 |
| RCV3 | G0/2 | SCH3B-SW | G0/1 |
| PC-xx | Fa0 | its school switch | Fa0/1 |

---

## 5. Addressing

One `/16` per site, so the plan is easy to read: `10.0` is Oshodi, `10.1` to `10.3` are the
receiver islands. In each island, `.0.x` is the receiver, `.1.x` school A, `.2.x` school B.

### Oshodi depot (10.0.0.0/16)

| VLAN | Name | Subnet | Gateway | Who |
|---|---|---|---|---|
| 10 | STAFF | 10.0.10.0/24 | 10.0.10.1 | Ministry PC (DHCP) |
| 20 | SERVERS | 10.0.20.0/24 | 10.0.20.1 | DEPOT-SRV 10.0.20.10 (static) |
| 30 | BUSYARD | 10.0.30.0/24 | 10.0.30.1 | AP-DEPOT, the bus (DHCP) |
| 99 | MGMT | 10.0.99.0/24 | 10.0.99.1 | OSHODI-SW 10.0.99.2 |
| 999 | UNUSED | none | none | Every unused switch port, and the trunk's native VLAN |

### Receiver islands (k = 1, 2, 3)

| Subnet | What | Addresses |
|---|---|---|
| 10.k.0.0/24 | The receiver's own network | RCVk 10.k.0.1, STORE-Rk 10.k.0.10 (static); the bus gets 10.k.0.128 to .254 by DHCP |
| 10.k.1.0/24 | School kA | Gateway 10.k.1.1; PC by DHCP from .100 |
| 10.k.2.0/24 | School kB | Gateway 10.k.2.1; PC by DHCP from .100 |
| 10.1.255.0/30 | RCV1 to SCH1A only | RCV1 10.1.255.1, SCH1A 10.1.255.2 |

The bus gets the **top half** of each receiver network (.128 to .254) so one access-list line can
tell the bus apart from the receiver's own equipment.

### Wireless

| Access point | SSID | Channel | Security | Passphrase (example; choose your own) |
|---|---|---|---|---|
| AP-DEPOT | MOLUE-DEPOT | 1 | WPA2-PSK, AES | `depot-yard-2026` |
| AP-R1 | MOLUE-R1 | 6 | WPA2-PSK, AES | `pole-161-key` |
| AP-R2 | MOLUE-R2 | 11 | WPA2-PSK, AES | `pole-169-key` |
| AP-R3 | MOLUE-R3 | 1 | WPA2-PSK, AES | `pole-215-key` |

Different passphrases per site mirror MOLUE's per-device keys: a stolen receiver's passphrase does
not open the others. A real rollout would use WPA2/WPA3-Enterprise with a certificate per device;
WPA2-PSK keeps the model simple.

---

## 6. Configuration

This is what `molue.pkt` contains. `CHANGE-ME` stands for the password; the model uses `molue-demo-2026`
everywhere, and a real network would not. Lines starting with `!` are comments; you can skip them.

### 6.1 Every router: the same hardening

```
enable
configure terminal
hostname RCV2
! use this router's own name: OSHODI, RCV1, RCV2, RCV3 or SCH1A. The key below needs it.
no ip domain-lookup
service password-encryption
enable secret CHANGE-ME
username admin secret CHANGE-ME
ip domain-name molue.local
banner motd ^Authorised MOLUE staff only.^
crypto key generate rsa general-keys modulus 1024
! 1024 is enough for the model; use 2048 or more on real equipment
ip ssh version 2
line console 0
 login local
line vty 0 4
 login local
 transport input ssh
end
```

### 6.2 OSHODI (depot router)

```
configure terminal
hostname OSHODI
interface g0/0
 no shutdown
interface g0/0.10
 encapsulation dot1Q 10
 ip address 10.0.10.1 255.255.255.0
interface g0/0.20
 encapsulation dot1Q 20
 ip address 10.0.20.1 255.255.255.0
interface g0/0.30
 encapsulation dot1Q 30
 ip address 10.0.30.1 255.255.255.0
 ip access-group BUSYARD-IN in
interface g0/0.99
 encapsulation dot1Q 99
 ip address 10.0.99.1 255.255.255.0
exit
ip dhcp excluded-address 10.0.10.1 10.0.10.99
ip dhcp excluded-address 10.0.30.1 10.0.30.99
ip dhcp pool STAFF
 network 10.0.10.0 255.255.255.0
 default-router 10.0.10.1
ip dhcp pool BUSYARD
 network 10.0.30.0 255.255.255.0
 default-router 10.0.30.1
exit
ip access-list extended BUSYARD-IN
 remark The bus may reach the depot server and nothing else
 permit udp any any eq bootps
 permit ip 10.0.30.0 0.0.0.255 host 10.0.20.10
 deny ip any any
exit
access-list 99 remark Only staff may manage the router
access-list 99 permit 10.0.10.0 0.0.0.255
line vty 0 4
 access-class 99 in
end
write memory
```

### 6.3 OSHODI-SW (depot switch)

```
enable
configure terminal
hostname OSHODI-SW
vlan 10
 name STAFF
vlan 20
 name SERVERS
vlan 30
 name BUSYARD
vlan 99
 name MGMT
vlan 999
 name UNUSED
exit
interface g0/1
 switchport mode trunk
 switchport trunk native vlan 999
 switchport trunk allowed vlan 10,20,30,99
interface fa0/1
 switchport mode access
 switchport access vlan 10
interface fa0/5
 switchport mode access
 switchport access vlan 20
interface fa0/9
 switchport mode access
 switchport access vlan 30
interface range fa0/1, fa0/5, fa0/9
 spanning-tree portfast
 spanning-tree bpduguard enable
interface range fa0/2-4, fa0/6-8, fa0/10-24, g0/2
 switchport mode access
 switchport access vlan 999
 shutdown
interface vlan 99
 ip address 10.0.99.2 255.255.255.0
 no shutdown
exit
ip default-gateway 10.0.99.1
end
write memory
```

### 6.4 RCV2 (receiver 2): the pattern for every receiver

```
configure terminal
hostname RCV2
interface g0/0
 description Receiver network: access point and store
 ip address 10.2.0.1 255.255.255.0
 ip access-group BUS-IN in
 no shutdown
interface g0/1
 description Point-to-point radio link to school 2A
 ip address 10.2.1.1 255.255.255.0
 no shutdown
interface g0/2
 description Point-to-point radio link to school 2B
 ip address 10.2.2.1 255.255.255.0
 no shutdown
exit
ip dhcp excluded-address 10.2.0.1 10.2.0.127
ip dhcp excluded-address 10.2.1.1 10.2.1.99
ip dhcp excluded-address 10.2.2.1 10.2.2.99
ip dhcp pool BUS
 network 10.2.0.0 255.255.255.0
 default-router 10.2.0.1
ip dhcp pool SCHOOL-2A
 network 10.2.1.0 255.255.255.0
 default-router 10.2.1.1
ip dhcp pool SCHOOL-2B
 network 10.2.2.0 255.255.255.0
 default-router 10.2.2.1
exit
ip access-list extended BUS-IN
 remark The bus may only talk to the store on this pole, never to the schools
 permit udp any any eq bootps
 deny ip 10.2.0.128 0.0.0.127 any
 permit ip any any
exit
access-list 98 remark Manage the router only from the store, on site
access-list 98 permit host 10.2.0.10
line vty 0 4
 access-class 98 in
end
write memory
```

**RCV3** is the same with `3` in place of `2` (10.3.x.x, SCHOOL-3A, SCHOOL-3B).

### 6.5 RCV1 and SCH1A (school 1B is reached through school 1A)

RCV1: the same as RCV2 for `g0/0`, the BUS pool, BUS-IN and access-list 98 (with `1` in place of
`2`). Its school side is different:

```
configure terminal
hostname RCV1
interface g0/1
 description Point-to-point radio link to school 1A
 ip address 10.1.255.1 255.255.255.252
 no shutdown
interface g0/2
 shutdown
exit
ip route 10.1.1.0 255.255.255.0 10.1.255.2
ip route 10.1.2.0 255.255.255.0 10.1.255.2
end
write memory
```

SCH1A (after the hardening in 6.1):

```
configure terminal
hostname SCH1A
interface g0/0
 description Link to receiver 1
 ip address 10.1.255.2 255.255.255.252
 no shutdown
interface g0/1
 description School 1A
 ip address 10.1.1.1 255.255.255.0
 no shutdown
interface g0/2
 description Link to school 1B
 ip address 10.1.2.1 255.255.255.0
 no shutdown
exit
ip route 0.0.0.0 0.0.0.0 10.1.255.1
ip dhcp excluded-address 10.1.1.1 10.1.1.99
ip dhcp excluded-address 10.1.2.1 10.1.2.99
ip dhcp pool SCHOOL-1A
 network 10.1.1.0 255.255.255.0
 default-router 10.1.1.1
ip dhcp pool SCHOOL-1B
 network 10.1.2.0 255.255.255.0
 default-router 10.1.2.1
end
write memory
```

### 6.6 Every receiver and school switch

Receiver switches have a name, their unused ports shut, and `portfast` with `bpduguard` on Fa0/1 and
Fa0/2. On each **school** switch, the school's port is locked to its one device (port security):

```
enable
configure terminal
hostname SCH2A-SW
interface fa0/1
 switchport mode access
 switchport port-security
 switchport port-security maximum 1
 switchport port-security mac-address sticky
 switchport port-security violation shutdown
 spanning-tree portfast
 spanning-tree bpduguard enable
interface range fa0/2-24, g0/2
 shutdown
end
write memory
```

`portfast` was not in the first plan. Building the model showed why it is needed: a school PC that was
switched off and on asked for its address while the switch port was still blocked by spanning tree
(about 30 seconds), got none, and stayed offline. `portfast` opens the port at once, and `bpduguard`
shuts it if someone plugs a switch into it.

### 6.7 The access points

Click the access point → *Config* → *Port 1*: set the SSID, the channel, **WPA2-PSK**, encryption
**AES**, and the passphrase from the table in section 5.

### 6.8 The servers and PCs

| Device | Settings (*Desktop* → *IP Configuration*, then *Services*) |
|---|---|
| DEPOT-SRV | Static 10.0.20.10 /24, gateway 10.0.20.1. *Services* → *FTP*: on; delete the default user `cisco`; add `ministry` (write, read, list) and `bus` (read, list only). The IOS images that Packet Tracer puts on every FTP server are deleted |
| STORE-Rk | Static 10.k.0.10 /24, gateway 10.k.0.1. *FTP*: on; delete `cisco`; add `bus` (write, read, list) and `school` (read, list only); delete the IOS images |
| MINISTRY-PC and every school PC | *DHCP* |
| BUS | *Config* → *Wireless0*: SSID `MOLUE-DEPOT`, WPA2-PSK, the depot passphrase. *IP Configuration*: DHCP |

The FTP accounts follow the same idea as MOLUE: only the bus can put files on a store, and schools
can only read them.

---

## 7. Building it again from nothing

The model is already built. To learn how it fits together, rebuild it by hand in this order, with a
check after each step (about 4 to 5 hours), under another file name.

| Phase | Do | Check | Time |
|---|---|---|---|
| 1 | Place all 31 devices, rename them, cable them, add the text notes | Every cable dot turns green (switch ports take about 30 s) | 45 min |
| 2 | Depot: 6.1, 6.2, 6.3, depot server and PC settings | Ministry PC gets a 10.0.10.x address; it can ping 10.0.20.10 | 45 min |
| 3 | Receiver 2 and its two schools fully: 6.1, 6.4, 6.6, store settings | PC-2A and PC-2B get addresses; both can ping 10.2.0.10 | 40 min |
| 4 | Receiver 3 (copy receiver 2), then receiver 1 and SCH1A (6.5) | PC-1B can ping 10.1.0.10 through SCH1A | 40 min |
| 5 | Wireless: 6.7 and the BUS settings | BUS gets 10.0.30.100 or above; it can ping 10.0.20.10 | 20 min |
| 6 | Run the tests in section 8 | All pass | 30 min |
| 7 | Screenshots (section 9), save | | 15 min |

If a PC shows an address starting with 169.254, it did not get one from DHCP: check the cable, the
router interface is `no shutdown`, and the pool's network line.

---

## 8. The demonstration and tests

`molue.pkt` is saved ready for this: the bus is at the depot and `exam-notice.txt` is already on
MINISTRY-PC, but nowhere else.

### 8.1 Carry one file from Oshodi to school 2B, by hand

1. **Publish at Oshodi.** On MINISTRY-PC, *Desktop* → *Command Prompt* (the notice reads *Exam
   timetable for school 2B: Mathematics, Monday 9:00*):
   ```
   ftp 10.0.20.10
   (user ministry, your password)
   put exam-notice.txt
   quit
   ```
2. **The bus loads at the depot.** On BUS, *Command Prompt*:
   ```
   ftp 10.0.20.10
   (user bus)
   get exam-notice.txt
   quit
   ```
3. **The bus drives to receiver 2.** On BUS: *Config* → *Wireless0*: SSID `MOLUE-R2` and its
   passphrase. In *Command Prompt*: `ipconfig /renew`, then `ipconfig`. It should now show
   10.2.0.128 or above. The bus has left the depot's network and joined the receiver's.
4. **The bus drops the file at the pole:**
   ```
   ftp 10.2.0.10
   (user bus)
   put exam-notice.txt
   quit
   ```
5. **The school collects it.** On PC-2B:
   ```
   ftp 10.2.0.10
   (user school)
   get exam-notice.txt
   quit
   ```
   Open it in *Text Editor*. The file has crossed from Oshodi to a school with no connection
   between them except the bus.

![The exam notice open on school 2B's PC](screenshots/4_file_at_school.png)

### 8.2 Tests

All eight were run on 19 December 2026 and gave the expected result.

| # | Test | From | Result | Shows |
|---|---|---|---|---|
| 1 | `ping 10.0.20.10` | PC-2B | Fails (*Destination host unreachable*) | The islands have no route to Oshodi: no internet, which is the whole point |
| 2 | `ping 10.2.1.100` (PC-2A's address) | BUS at receiver 2 | Fails (*Destination host unreachable*) | BUS-IN: the bus cannot reach the schools |
| 3 | `ping 10.2.0.10` | BUS at receiver 2 | Works | The bus can reach the store |
| 4 | `put` a file as user `school` | PC-2A | Refused (*permission denied*) | Schools can only read |
| 5 | `ssh -l admin 10.2.0.1` | PC-2A | Refused; the same command from STORE-R2 logs in | Routers are managed only from the store |
| 6 | Plug a second PC into SCH2A-SW Fa0/1 in place of PC-2A, then ping | New PC | The ping fails and the port shuts down (red), 1 violation counted | Port security: a strange device is refused |
| 7 | Bus at receiver 3 with the **depot's** passphrase | BUS | Does not connect; with receiver 3's own passphrase it does | Each site has its own key |
| 8 | `show access-lists` | RCV2 | The deny line counts 5 blocked packets after test 2 | The rule really fired |

### 8.3 Withdrawing a stolen school device

As in MOLUE, when school 3B's device is reported stolen, Oshodi withdraws it. Here, on RCV3:

```
configure terminal
ip access-list extended WITHDRAWN
 remark School 3B's device withdrawn: may be in a thief's hands
 deny ip 10.3.2.0 0.0.0.255 host 10.3.0.10
 permit ip any any
interface g0/2
 ip access-group WITHDRAWN in
end
```

Then `ftp 10.3.0.10` from PC-3B times out, and from PC-3A still works (both checked). The saved model does
not have this list, so you can show it live; close without saving afterwards. **Be honest about the
difference:** in MOLUE the withdrawal list travels on the bus and is signed; here a technician types
it on the router.

### 8.4 The Physical view: the bus has to be there

![The network on the map, with the bus at receiver 2](screenshots/9_physical.png)

In `molue-physical.pkt`, press **Physical** at the top left (zoom out if the map does not fit). The
depot, the three receivers and the six schools are separate sites, and the purple circles show how far
each access point's Wi-Fi reaches. So the bus cannot join a receiver by changing its settings alone: it
has to be there.

To repeat the demonstration in 8.1 on the map, do the same steps, but at step 3 drag `BUS` along the
road to the left of receiver 2, into its purple circle, before `ipconfig /renew`.

Run on 21 December 2026, with receiver 2's correct SSID and passphrase set on the bus each time:

| Bus to receiver 2's access point | Result |
|---|---|
| 8.5 km (still at Oshodi) | No connection |
| 674 m | No connection |
| 277 m | No connection |
| 180 m | Connected, address 10.2.0.128 |

With the bus then moved between the two sites, the exam notice was carried from Oshodi to school 2B, and
all six schools reached their receiver's store.

**What the map does not show.**

- **Distances along the road are not to scale.** Packet Tracer's map is 20 km wide and the road is
  233 km long. Only the links from receivers to schools (2 to 3 km) are to scale.
- **The Wi-Fi range is Packet Tracer's default**, not a prediction for this road. The range
  MOLUE's results use comes from the simulator's radio model.
- **The school links are cables standing in for radio links.** A real copper Ethernet cable stops at
  100 m. Packet Tracer's cable length limit is off, which is its default, so these work at 2 to 3 km.

---

## 9. Screenshots

Taken from the running model, in [screenshots/](screenshots/):

| Picture | Shows |
|---|---|
| [1_topology](screenshots/1_topology.png) | The whole network, with the bus on the depot's Wi-Fi |
| [2_bus_at_depot](screenshots/2_bus_at_depot.png) | The bus's address at Oshodi, 10.0.30.100 |
| [3_bus_at_receiver2](screenshots/3_bus_at_receiver2.png) | The bus at receiver 2 (10.2.0.128): it reaches the store, not school 2A |
| [4_file_at_school](screenshots/4_file_at_school.png) | The exam notice open at school 2B |
| [5_isolation](screenshots/5_isolation.png) | School 2B cannot reach Oshodi |
| [6_acl_hits](screenshots/6_acl_hits.png) | Receiver 2's access list, with blocked packets counted |
| [7_withdrawn](screenshots/7_withdrawn.png) | School 3B reaching its store, then refused after it is withdrawn |
| [8_stranger_refused](screenshots/8_stranger_refused.png) | A strange PC in school 2A's port: the port shuts down |
| [9_physical](screenshots/9_physical.png) | The Physical view, with the bus at receiver 2 |

---

## 10. What to say about it

In an application or interview, one or two sentences:

> I also designed the network in Cisco Packet Tracer: addressing, VLANs, wireless security,
> routing and access lists for the depot, three receivers and six schools, with each receiver and
> its schools as an island with no internet. Packet Tracer cannot carry files automatically, so
> in the model the bus's role is played by hand.

Do not call it a test of MOLUE: it is a design of the network it would run on.
