function h = msgbox(msg, varargin)
% P2-08 battery: recording stub for MATLAB's msgbox (GraphVar's group step shows one when the random-network function is not
% null_model_und_sign); the call is logged in P208.dlg and nothing is shown.
global P208
P208.dlg{end+1} = struct('fn', 'msgbox', 'title', '', 'text', msg, 'buttons', {{}}, 'answer', '');
h = [];
end
