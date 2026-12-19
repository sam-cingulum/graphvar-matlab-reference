function h = errordlg(msg, varargin)
% Negative-zero battery: recording stub for MATLAB's errordlg. The call is logged in NZ.dlg and nothing is shown.
global NZ
NZ.dlg{end+1} = struct('fn', 'errordlg', 'title', '', 'text', msg, 'buttons', {{}}, 'answer', '');
h = [];
end
