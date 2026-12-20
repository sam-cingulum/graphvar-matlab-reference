function [returnVal, dialogData] = GraphVar_getDialogData(handles, varargin)
% P2-08 battery (part hz only): the window is read by GraphVar's own function from list boxes and edit fields; here it returns exactly the
% values the job was run with (P208.dd, set by the driver from the job record). Nothing is computed.
global P208
returnVal = 1;
dialogData = P208.dd;
end
