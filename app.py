import json
import mido
import time
from pythonosc import udp_client
from threading import Thread




class MIDIhandler(Thread):
    def __init__(self):
        with open('settings.json', 'r') as f:
            self.settings = json.load(f)
        try:
            self.inport = mido.open_input('APC mini mk2 0')
            self.outport = mido.open_output('APC mini mk2 1')
        except OSError:
            print('no device plugged in')
            quit()
        self.fxrate = 0.2
        self.colorToUpdate = False

        ip=self.settings['eos_ip']['value']
        port=self.settings['eos_port']['value']

        self.osc = udp_client.SimpleUDPClient(ip,port,timeout=10)

        #introduce ourselves to the device
        self.outport.send(mido.Message.from_bytes([0xF0, 0x47, 0x7F, 0x4F, 0x60, 0x00, 0x04, 0x00, 0x00, 0x01, 0x00, 0xF7]))

        # Thread.__init__(self)
        # self.daemon = True
        # self.start()

    def reset(self):
        self.outport.send(mido.Message.from_bytes([0xF0, 0x47, 0x7F, 0x4F, 0x60, 0x00, 0x04, 0x00, 0x00, 0x01, 0x00, 0xF7]))
        self.sendSysExColor(0,63,0,0,0)
        for i in range(100,127):
            msg=mido.Message('note_on', note=i, velocity=0)
            self.outport.send(msg)

    def sendNote(self, channel, index, velocity):
        self.outport.send(mido.Message('note_on', channel=channel, note=index, velocity=velocity))

    def mapRange(self, num, inputMin=0, inputMax=127, outputMin=0.0, outputMax=1.0):
        return outputMin + (((num - inputMin) / (inputMax - inputMin)) * (outputMax - outputMin))

    def sendSysExColor(self, noteStart, noteEnd, r, g, b):
        # rewrite this to be more generic than just color?
        # that being said: color is the primary reason to mess around with sysex here...

        # print('======START=====')
        # rgb = [r,g,b]
        # print(rgb)
        # rgb=map(int,rgb)
        # print(rgb)
        # rgb=list(rgb)
        # print(rgb)
        # print(type(rgb))
        # print(type(rgb[0]))
        # r,g,b=rgb
        # print('r:',r)
        # print(type(rgb))
              
        r,g,b=list(map(int,[r,g,b]))
        
        match noteStart:
            case int():
                msgLength=1*8
                msg = [ 0x47, 0x7F, 0x4F, 0x24, 
                        0x00, msgLength,
                        noteStart, noteEnd,
                        r >> 7, r & 127,
                        g >> 7, g & 127,
                        b >> 7, b & 127 ]
                self.outport.send(mido.Message('sysex', data=msg))
            case list():
                msgLength=len(noteStart)*8
                msg = [ 0x47, 0x7F, 0x4F, 0x24, 
                        0x00, msgLength]

                # print('noteStart:',noteStart)
                for note in range(0,len(noteStart)):
                    # print('note:',note)
                    msg+=[  noteStart[note], noteEnd[note],
                            r >> 7, r & 127,
                            g >> 7, g & 127,
                            b >> 7, b & 127 ]
                
                self.outport.send(mido.Message('sysex', data=msg))

    def sendOSC(self, msg, arg=0):
        try:
            self.osc.send_message(msg,arg)
        except:
            print('sendOSC() encountered an error.')
            print('msg:',msg)
            print('arg:',arg)

    def filter_inputs(self,key,value=None):
        notes = []
        for n in self.settings['inputs']:
            if key in n:
                if value:
                    if value not in n:
                        break
                    notes.append(n)

        return notes

    def getNoteColor(self,note):
        color = self.settings['inputs'][note]['color']
        color = self.settings['colors'][color]
        return color

    def initColor(self):
        colors = self.settings['colors']

        for note in [b for b in self.settings['inputs'] if b['type']=="rgb-pad"]:
            index=note['note']
            r,g,b = list(map(lambda key: colors[note['color']]['inactive'][key], ['r','g','b']))
            
            self.sendSysExColor(index,index,r,g,b)

        for note in [b for b in self.settings['inputs'] if b['type']=="monocolor-button"]:
            index=note['note']
            if 'osc_string' in note and note['osc_string']:
                self.sendNote(0,index,127)
            else:
                self.sendNote(0,index,0)

    def updateButtonColor(self,note,isActive):
        if note['color'] != 'unused':
            color = self.settings['colors'][note['color']]
            if isActive:
                color = color['active']
            else:
                color = color['inactive']

            r,g,b = list(map(lambda key: self.settings['colors'][note['color']]['inactive'][key], ['r','g','b']))
            self.sendSysExColor(note,note,r,g,b)

    def handleCC(self,msg):
        val = self.mapRange(msg.value)
        for control_channel in [b for b in self.settings['inputs'] if 'cc' in b and b['cc'] == msg.control]:
            if 'osc_string' in control_channel:
                if type(control_channel['osc_string']) == list:
                    for string in control_channel['osc_string']:
                        self.sendOSC(string,val)
                else:
                    self.sendOSC(control_channel['osc_string'],val)

    def handleNoteIn(self,msg,arg):
        arg=int(arg) # osc arguments have to be int for pythonosc

        for note in [b for b in self.settings['inputs'] if 'note' in b and b['note']==msg.note]:
            if 'color' in note:
                self.updateButtonColor(note,isActive=arg)
            if 'osc_string' in note :
                osc_string=note['osc_string']
                if type(osc_string) is list:
                    for string in osc_string: self.sendOSC(string,arg=arg)
                else:
                    self.sendOSC(osc_string,arg=arg)

            if 'updateColor' in note:
                self.colorToUpdate=note['updateColor']
            elif self.colorToUpdate:
                self.updateSettingsColor(msg.note)

    def listen(self):
        for msg in self.inport:
            match msg.type:
                case 'note_on':
                    self.handleNoteIn(msg,arg=1)
                case 'note_off':
                    self.handleNoteIn(msg,arg=0)
                case 'control_change':
                    self.handleCC(msg)
                    
    def updateSettingsColor(self,note):
        color=self.getNoteColor(note)
        self.settings['colors'][self.colorToUpdate].update(color)
        self.colorToUpdate=False
        self.initColor()

    # def listenFXRate(self,faderIndex=56):
    #     # set the sleep time based on a fader level
    #     for msg in self.inport:
    #         # print('msg:',msg)
    #         if msg.is_cc():
    #             # print('control:',msg.control)
    #             # print('value:',msg.value)
    #             match msg.control:
    #                 case faderIndex:
    #                     # print(faderIndex)
    #                     self.fxrate=msg.value

    # def cycle(self):
    #     with open('settings.json', 'r') as f:
    #         settings = json.load(f)
         
    #     while True:
    #         for i, row in enumerate(settings['inputs']['main']):
    #             for j, button in enumerate(row):
    #                 # print ('row: '+str(i)+', col: '+str(j))
    #                 # print('button: '+str(row))
    #                 note = i*8 + j
    #                 self.sendSysExColor(self.outport, note, note, 255,60,80)
    #                 # time.sleep(0.02)

    #         for i, row in enumerate(settings['inputs']['main']):
    #             for j, button in enumerate(row):
    #                 # print ('row: '+str(i)+', col: '+str(j))
    #                 # print('button: '+str(row))
    #                 note = i*8 + j
    #                 self.sendSysExColor(self.outport, note, note, 0,0,0)
    #                 # time.sleep(0.02)

    # def cycleDiagonal(self, rgb=[255,255,255], rgb2=[0,0,0], rgb3=[0,0,0], loop=False):
    #     setfxRate=Thread(target=self.listenFXRate)
    #     setfxRate.start()

    #     match rgb:
    #         case dict():
    #             r = rgb['r']
    #             g = rgb['g']
    #             b = rgb['b']
    #         case list():
    #             r = rgb[0]
    #             g = rgb[1]
    #             b = rgb[2]
    #         case _:
    #             print('not an accepted value for rgb')

    #     match rgb2:
    #         case dict():
    #             r2 = rgb2['r']
    #             g2 = rgb2['g']
    #             b2 = rgb2['b']
    #         case list():
    #             r2 = rgb2[0]
    #             g2 = rgb2[1]
    #             b2 = rgb2[2]
    #         case _:
    #             print('not an accepted value for rgb2')

    #     match rgb3:
    #         case dict():
    #             r3 = rgb3['r']
    #             g3 = rgb3['g']
    #             b3 = rgb3['b']
    #         case list():
    #             r3 = rgb3[0]
    #             g3 = rgb3[1]
    #             b3 = rgb3[2]
    #         case _:
    #             print('not an accepted value for rgb3')

    #     noteArr = []
    #     # print('init noteArr:',noteArr)

    #     rowLen=len(self.settings['inputs']['main'])
    #     # print('rowLen:',rowLen)
    #     numOfButtons=len(self.settings['inputs']['main'][0])*rowLen
    #     # print('numOfButtons:',numOfButtons)

    #     noteArrPrev = []
    #     noteArrPrevPrev = []
        
    #     while True:
    #         for i in range(0,rowLen*2-2):
    #             # print('i:',i)

    #             noteArr = []

    #             for j in range(i%7,numOfButtons,7):
    #                 # print('j:',j)
    #                 noteArr.append(j%64)
    #             # print('noteArr:',noteArr)8
    #             self.sendSysExColor(noteArr,noteArr,r,g,b)
    #             if len(noteArrPrev):
    #                 self.sendSysExColor(noteArrPrev,noteArrPrev,r2,g2,b2)
    #             if len(noteArrPrevPrev):
    #                 self.sendSysExColor(noteArrPrevPrev,noteArrPrevPrev,r3,g3,b3)

    #             noteArrPrevPrev=noteArrPrev
    #             noteArrPrev=noteArr

    #             rate = self.mapRange(self.fxrate, 0, 127, 0.8, 0.02)

    #             time.sleep(rate)
    #             # time.sleep(0.1)
    #             # input('enter to continue')

    #         if (not loop): break
    #     # setfxRate.join()
       
    def run(self):
        self.initColor()
        listener = Thread(target=self.listen)
        listener.start()
        listener.join()



class OSCHandler():
    def __init__(self):
        with open('settings.json', 'r') as f:
            self.settings = json.load(f)

        ip=self.settings['eos_ip']['value']
        port=self.settings['eos_port']['value']

        self.osc = udp_client.SimpleUDPClient(ip,port,timeout=10)

    def sendMessage(self, msg, arg=0):
        try:
            self.osc.send_message(msg,arg)
        except:
            print('sendOSC() encountered an error.')
            print('msg:',msg)
            print('arg:',arg)



try:
    app=MIDIhandler()
    app.run()
except KeyboardInterrupt, EOFError:
    print()
    print('terminating program')
    print('press ctrl-c again')
        
