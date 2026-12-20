function h = errordlg(msg, varargin)
% P2-08 battery: recording stub for MATLAB's errordlg; the call is logged in P208.dlg and nothing is shown.
global P208
P208.dlg{end+1} = struct('fn', 'errordlg', 'title', '', 'text', msg, 'buttons', {{}}, 'answer', '');
h = [];
end
