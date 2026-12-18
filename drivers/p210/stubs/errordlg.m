function h = errordlg(msg, varargin)
% P2-10 battery: recording stub for MATLAB's errordlg. The call is logged in P210.dlg and nothing is shown.
global P210
P210.dlg{end+1} = struct('fn', 'errordlg', 'title', '', 'text', msg, 'buttons', {{}}, 'answer', '');
h = [];
end
