function varargout = small_world_propensity(varargin)
% G3 battery (P2-11 section 4.2, item 2; H4). Follows the spec wording only: the seeding wrapper for small-world propensity (SWP), in the
% pattern of P2-10 section 4 (which drivers/p210/common/p210_call.m implements). Same name as GraphVar's function, first on the path.
% On entry, if the call is outermost and the input is non-empty, it takes the next k' place, reseeds with
% rng(mod(J + 2^31 + k' - 1, 2^32), 'twister'), calls GraphVar's own small_world_propensity through the handle the driver captured
% before this folder was added to the path (global P210O.small_world_propensity; all arguments, all requested outputs), and logs kind
% 'meas', name, k', seed, the input's size and digest, the first output's digest and after (the next four rand values, state restored).
% GraphVar's own function runs unchanged: no copy and no edit. The binary menu item small_world_propensity_bin calls this function with
% 'bin', so one evaluation of either item is one k' place (binary position 51, weighted position 45).
% Driver duty (g3_job): P210O.small_world_propensity = str2func('small_world_propensity') BEFORE this folder is added to the path.
[varargout{1:max(nargout, 1)}] = p210_call('small_world_propensity', 'meas', p210_orig('small_world_propensity'), nargout, varargin{:});
end
