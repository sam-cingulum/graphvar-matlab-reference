function varargout = c_null_model_und_sign(W, bins)
% P2-08 battery: GraphVar's menu item calls a C++ MEX that seeds itself from std::random_device on every call (DEVIATIONS 32), so no
% run can be repeated. Here the call is replaced by the engine's rule (P2-05 section 2.8): BCT null_model_und_sign(W, bins, 1), with the
% stream set by the engine's network seed (kind 'net', P2-05 section 5.1).
global P208
fh = @(X, b) null_model_und_sign(X, b, 1);
[varargout{1:max(nargout, 1)}] = p208_call('c_null_model_und_sign', 'net', fh, 1, W, bins);
end
