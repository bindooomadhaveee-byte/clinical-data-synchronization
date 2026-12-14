"""Command-line interface for a clinic node.

Examples:
  python -m client.cli --clinic clinicA add "Asha Rao" --dob 1990-04-12 --diagnosis Asthma
  python -m client.cli --clinic clinicA list
  python -m client.cli --clinic clinicA sync
"""
import argparse
from client.node import ClinicNode


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--clinic", required=True, help="clinic id, e.g. clinicA")
    p.add_argument("--server", default="http://localhost:5000")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add"); a.add_argument("name")
    a.add_argument("--dob", default=""); a.add_argument("--diagnosis", default="")
    a.add_argument("--notes", default="")
    u = sub.add_parser("update"); u.add_argument("id")
    u.add_argument("--diagnosis"); u.add_argument("--notes"); u.add_argument("--dob")
    d = sub.add_parser("delete"); d.add_argument("id")
    sub.add_parser("list"); sub.add_parser("sync")

    args = p.parse_args()
    node = ClinicNode(args.clinic, f"{args.clinic}.db", args.server)

    if args.cmd == "add":
        print("Added", node.add_record(args.name, args.dob, args.diagnosis, args.notes))
    elif args.cmd == "update":
        ch = {k: v for k, v in (("diagnosis", args.diagnosis), ("notes", args.notes),
                                ("dob", args.dob)) if v is not None}
        node.update_record(args.id, **ch); print("Updated")
    elif args.cmd == "delete":
        node.delete_record(args.id); print("Deleted")
    elif args.cmd == "list":
        for r in node.list_records():
            print(f"{r['id']}  {r['patient_name']:<20} {r['dob']:<11} {r['diagnosis']}"
                  f"{'  *unsynced' if r['dirty'] else ''}")
    elif args.cmd == "sync":
        print(node.sync())


if __name__ == "__main__":
    main()
