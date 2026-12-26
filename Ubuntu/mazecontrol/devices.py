#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Thu Jun 24 16:20:50 2021

@author: blairlab
"""

import subprocess
import time
import threading
import pyaudio
import numpy as np
import zmq
import json

import local_config
import sim
from mazecontrol import log

_log = log.get('devices')

# The Modbus devices (barriers, pumps, room lights) are in mazecontrol/modbus.py.

def update_json(file_name, key, value):
    with open(file_name, 'r+') as f:
        json_file = json.load(f)
        json_file[key] = int(value)
        f.seek(0)
        json.dump(json_file, f, indent=4)
        f.truncate()

def get_value_json(file_name, key):
    with open(file_name, 'r') as f:
        json_file = json.load(f)
        value = json_file[key]
    return value

class StimulusDisplay:

    def __init__(self):
        self.zmq_context = zmq.Context.instance()
        config = local_config.load()
        self.IP_DISPLAY_A = config['display_a_host']
        self.IP_DISPLAY_B = config['display_b_host']
        self.PORT_DISPLAY_A = '5001'
        self.PORT_DISPLAY_B = '5002'
        self.PID_display_a = 0
        self.PID_display_b = 0
        self.client_display_a = None
        self.client_display_b = None
        self.REQUEST_TIMEOUT = 2500

    def launchStimulusDisplay(self):
        self.PID_display_a = get_value_json('state_variables_ryan.json', 'PID_display_a')
        if self.PID_display_a == 0:
            cmd_a = f"ssh -f pi@{self.IP_DISPLAY_A} \"sh -c 'nohup Run_StimulusDisplayRaspiZeroMQ.sh" \
                  "> ~/Python/ZMQ_output.txt 2>&1 & exit'\""
            subprocess.call(cmd_a, shell=True)
            self.client_display_a = self.zmq_context.socket(zmq.REQ)
            self.client_display_a.connect(f'tcp://{self.IP_DISPLAY_A}:{self.PORT_DISPLAY_A}')
            self.client_display_a.send_string('Start')
            self.PID_display_a = self.client_display_a.recv_string()
            update_json('state_variables_ryan.json', 'PID_display_a', self.PID_display_a)
            _log.info(f'Display A connected and recv PID: {self.PID_display_a}')
        else:
            cmd = f"ssh pi@{self.IP_DISPLAY_A} ps -p {self.PID_display_a}"
            process = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate()

            if f'{self.PID_display_a}'.encode() in stdout:
                _log.info(f'Screen set A is running with PID={self.PID_display_a}: Setting up connection to server')
                self.client_display_a = self.zmq_context.socket(zmq.REQ)
                self.client_display_a.connect(f'tcp://{self.IP_DISPLAY_A}:{self.PORT_DISPLAY_A}')
                self.client_display_a.send_string('1')
                a_reply = self.client_display_a.recv_string()
                _log.debug(f'Sent value=1 to monitors: monitor a reply = {a_reply}')

            else:
                _log.info(f'Screen set A PID is not 0 and PID={self.PID_display_a} is not running. Testing Connection')
                self.client_display_a = self.zmq_context.socket(zmq.REQ)
                self.client_display_a.connect(f'tcp://{self.IP_DISPLAY_A}:{self.PORT_DISPLAY_A}')
                self.client_display_a.send_string('9')
                if (self.client_display_a.poll(self.REQUEST_TIMEOUT) & zmq.POLLIN) != 0:
                    msg = self.client_display_a.recv_string()
                    msg_sent = msg[0]
                    msg_PID = msg[2:]
                    _log.debug(f'msg value 9 and received {msg_sent}')
                    _log.info('Display A is running saving correct PID number. Connection is running.')
                    update_json('state_variables_ryan.json', 'PID_display_a', msg_PID)
                else:
                    _log.info('Nothing is running on Display A, launching Display A script and resetting PID')
                    self.client_display_a.setsockopt(zmq.LINGER, 0)
                    self.client_display_a.close()
                    cmd_a = f"ssh -f pi@{self.IP_DISPLAY_A} \"sh -c 'nohup Run_StimulusDisplayRaspiZeroMQ.sh" \
                            "> ~/Python/ZMQ_output.txt 2>&1 & exit'\""
                    subprocess.call(cmd_a, shell=True)
                    self.client_display_a = self.zmq_context.socket(zmq.REQ)
                    self.client_display_a.connect(f'tcp://{self.IP_DISPLAY_A}:{self.PORT_DISPLAY_A}')
                    self.client_display_a.send_string('Start')
                    self.PID_display_a = self.client_display_a.recv_string()
                    update_json('state_variables_ryan.json', 'PID_display_a', self.PID_display_a)
                    _log.info(f'Display A connected and recv PID: {self.PID_display_a}')

        self.PID_display_b = get_value_json('state_variables_ryan.json', 'PID_display_b')
        if self.PID_display_b == 0:
            cmd_b = f"ssh -f pi@{self.IP_DISPLAY_B} \"sh -c 'nohup Run_StimulusDisplayRaspiZeroMQ.sh" \
                  "> ~/Python/ZMQ_output.txt 2>&1 & exit'\""
            subprocess.call(cmd_b, shell=True)
            self.client_display_b = self.zmq_context.socket(zmq.REQ)
            self.client_display_b.connect(f'tcp://{self.IP_DISPLAY_B}:{self.PORT_DISPLAY_B}')
            self.client_display_b.send_string('Start')
            self.PID_display_b = self.client_display_b.recv_string()
            update_json('state_variables_ryan.json', 'PID_display_b', self.PID_display_b)
            _log.info(f'Display B connected and recv PID: {self.PID_display_b}')
        else:
            cmd = f"ssh pi@{self.IP_DISPLAY_B} ps -p {self.PID_display_b}"
            process = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate()

            if f'{self.PID_display_b}'.encode() in stdout:
                _log.info(f'Screen set B is running with PID={self.PID_display_b}: Setting up connection to server')
                self.client_display_b = self.zmq_context.socket(zmq.REQ)
                self.client_display_b.connect(f'tcp://{self.IP_DISPLAY_B}:{self.PORT_DISPLAY_B}')
                self.client_display_b.send_string('1')
                b_reply = self.client_display_b.recv_string()
                _log.debug(f'Sent value=1 to monitors: monitor a reply = {b_reply}')
            else:
                _log.info(f'Screen set B PID is not 0 and PID={self.PID_display_b} is not running. Testing Connection')
                self.client_display_b = self.zmq_context.socket(zmq.REQ)
                self.client_display_b.connect(f'tcp://{self.IP_DISPLAY_B}:{self.PORT_DISPLAY_B}')
                self.client_display_b.send_string('9')
                if (self.client_display_b.poll(self.REQUEST_TIMEOUT) & zmq.POLLIN) != 0:
                    msg = self.client_display_b.recv_string()
                    msg_sent = msg[0]
                    msg_PID = msg[2:]
                    _log.debug(f'msg value 9 and received {msg_sent}')
                    _log.info('Display B is running saving correct PID number. Connection is running.')
                    update_json('state_variables_ryan.json', 'PID_display_b', msg_PID)
                else:
                    _log.info('Nothing is running on Display B, launching Display B script and resetting PID')
                    self.client_display_b.setsockopt(zmq.LINGER, 0)
                    self.client_display_b.close()
                    cmd_b = f"ssh -f pi@{self.IP_DISPLAY_B} \"sh -c 'nohup Run_StimulusDisplayRaspiZeroMQ.sh" \
                            "> ~/Python/ZMQ_output.txt 2>&1 & exit'\""
                    subprocess.call(cmd_b, shell=True)
                    self.client_display_b = self.zmq_context.socket(zmq.REQ)
                    self.client_display_b.connect(f'tcp://{self.IP_DISPLAY_B}:{self.PORT_DISPLAY_B}')
                    self.client_display_b.send_string('Start')
                    self.PID_display_b = self.client_display_b.recv_string()
                    update_json('state_variables_ryan.json', 'PID_display_b', self.PID_display_b)
                    _log.info(f'Diplay B connected and recv PID: {self.PID_display_b}')

    def send_string_stimulus_display(self, value):
        # Logged before the wait for the answers: a display that never answers leaves this
        # as the last line.
        _log.debug('Sending %s to monitors', value)
        self.client_display_a.send_string(value)
        self.client_display_b.send_string(value)
        a_reply = self.client_display_a.recv_string()
        b_reply = self.client_display_b.recv_string()
        _log.debug(f'Sent {value} to monitors: monitor a reply = {a_reply}, monitor b reply= {b_reply}')

    def blankDisplays(self):
        self.send_string_stimulus_display('1')

    def virtualNorthAtTrueNorth(self):
        self.send_string_stimulus_display('2')

    def virtualNorthAtTrueEast(self):
        self.send_string_stimulus_display('3')

    def virtualNorthAtTrueSouth(self):
        self.send_string_stimulus_display('4')

    def virtualNorthAtTrueWest(self):
        self.send_string_stimulus_display('5')

    def whiteDisplays(self):
        self.send_string_stimulus_display('6')

    def grey_displays(self):
        self.send_string_stimulus_display('7')

    def turn_off_signal_power(self):
        self.send_string_stimulus_display('10')

    def turn_on_signal_power(self):
        self.send_string_stimulus_display('11')

    def exitScript(self):
        self.client_display_a.send_string('8')
        a_reply = self.client_display_a.recv_string()
        self.client_display_b.send_string('8')
        b_reply = self.client_display_b.recv_string()
        _log.debug(f'Sent 8 to monitors: monitor a reply = {a_reply}, monitor b reply= {b_reply}')
        _log.info('Exiting monitor control script')
        update_json('state_variables_ryan.json', 'PID_display_a', 0)
        update_json('state_variables_ryan.json', 'PID_display_b', 0)
        self.client_display_a.close()
        self.client_display_b.close()
