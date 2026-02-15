#!/usr/bin/env python

import argparse
import os
import sys
from pathlib import Path
from time import sleep

import cv2
import requests


mydir = Path(__file__).parent


def read_file(f):
    with open(mydir / f, encoding="utf-8") as xml:
        return xml.read()


# Set the name of the XML file.
xml_docs = {
    k: read_file(v)
    for k, v in [
        (105, "postup.xml"),  # i
        (44, "postdown.xml"),  # ,(comma)
        (106, "postleft.xml"),  # j
        (108, "postright.xml"),  # l
        (107, "poststop.xml"),  # k
    ]
}


def parse_args():
    parser = argparse.ArgumentParser(description="V380 stream + PTZ controller")
    parser.add_argument("--host", default=os.getenv("V380_HOST", "197.245.110.111"))
    parser.add_argument("--onvif-port", type=int, default=int(os.getenv("V380_ONVIF_PORT", "8899")))
    parser.add_argument("--rtsp-port", type=int, default=int(os.getenv("V380_RTSP_PORT", "554")))
    parser.add_argument("--username", default=os.getenv("V380_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("V380_PASSWORD", ""))
    parser.add_argument("--channel", default=os.getenv("V380_RTSP_CHANNEL", "ch00_0"))
    parser.add_argument(
        "--ptz-duration",
        type=float,
        default=float(os.getenv("V380_PTZ_DURATION", "0.5")),
        help="How long to move before sending stop",
    )
    parser.add_argument(
        "--request-timeout",
        type=float,
        default=float(os.getenv("V380_REQUEST_TIMEOUT", "3")),
        help="HTTP timeout for PTZ requests in seconds",
    )
    return parser.parse_args()


def build_rtsp_url(args):
    auth = ""
    if args.username:
        auth = f"{args.username}:{args.password}@"
    return f"rtsp://{auth}{args.host}:{args.rtsp_port}/live/{args.channel}"


def send_ptz(ptz_url, xml, timeout):
    requests.post(ptz_url, data=xml, timeout=timeout)


def watch_camera(args):
    rtsp_url = build_rtsp_url(args)
    ptz_url = f"http://{args.host}:{args.onvif_port}/onvif/ptz"

    cam = cv2.VideoCapture(rtsp_url)
    if not cam.isOpened():
        print(f"Unable to open RTSP stream: {rtsp_url}", file=sys.stderr)
        return 1

    cv2.namedWindow("test")
    img_counter = 0

    while True:
        ret, frame = cam.read()
        if not ret or frame is None:
            print("Unable to read frame; stopping.", file=sys.stderr)
            break

        cv2.imshow("test", frame)
        k = cv2.waitKey(1) % 256

        if k == 27:
            # ESC pressed
            print("Escape hit, closing...")
            break

        if k == 32:
            # SPACE pressed
            img_name = f"opencv_frame_{img_counter}.png"
            cv2.imwrite(img_name, frame)
            print(f"{img_name} written!")
            img_counter += 1
            continue

        if k == 255:
            continue

        xml = xml_docs.get(k)
        if not xml:
            print(
                "Invalid key:",
                chr(k),
                "\nPress one of (i/,/j/l/k/[SPACE]/[ESC])"
                " for (up/down/left/right/stop/[write-png]/[exit]), respectively.",
                file=sys.stderr,
            )
            continue

        try:
            send_ptz(ptz_url, xml, args.request_timeout)
            if k != 107:  # don't re-send stop
                sleep(args.ptz_duration)
                send_ptz(ptz_url, xml_docs[107], args.request_timeout)
        except requests.RequestException as exc:
            print(f"PTZ request failed: {exc}", file=sys.stderr)

    cam.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(watch_camera(parse_args()))
