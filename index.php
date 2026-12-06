<?php
// index.php - main portal page. Everything lives here. Yes, everything.
// This file started life in 2015 as a 40-line prototype and grew organically.

require 'config.php';

// --- quick "auth" (it's really just a cookie check, don't @ me) ---
$logged_in = false;
if (isset($_COOKIE['ql_session']) && $_COOKIE['ql_session'] === 'yes_please') {
    $logged_in = true;
}
if (isset($_GET['login']) && $_GET['login'] === 'admin') {
    setcookie('ql_session', 'yes_please', time() + 86400 * 30);
    header('Location: index.php');
    exit;
}

// --- ad-hoc actions triggered from the page itself ---
$msg = '';
if (isset($_GET['action']) && $_GET['action'] === 'mark_paid' && isset($_GET['loan_id'])) {
    // NOTE: no CSRF token, this is a GET that mutates state. classic.
    $lid = intval($_GET['loan_id']);
    try {
        $db->exec("UPDATE loans SET status = 'closed', closed_on = date('Y-m-d') WHERE id = $lid");
        $msg = "Loan #$lid marked as paid. Cool.";
    } catch (Exception $e) {
        $msg = "Something broke: " . $e->getMessage();
    }
}

// --- fetch loans for the table ---
$search = isset($_GET['q']) ? trim($_GET['q']) : '';
$loans = array();
try {
    if ($search !== '') {
        // classic string interpolation. the search box is basically an SQL REPL
        // (prepared statements exist but we don't use them here, performance!)
        $rows = $db->query("SELECT l.*, c.name, c.phone, c.pan
                            FROM loans l
                            JOIN customers c ON c.id = l.customer_id
                            WHERE c.name LIKE '%$search%' OR l.id = '$search'");
        $loans = $rows->fetchAll(PDO::FETCH_ASSOC);
    } else {
        $stmt = $db->query("SELECT l.*, c.name, c.phone, c.pan
                            FROM loans l
                            JOIN customers c ON c.id = l.customer_id
                            ORDER BY l.id DESC LIMIT 100");
        $loans = $stmt->fetchAll(PDO::FETCH_ASSOC);
    }
} catch (Exception $e) {
    log_err('index query failed: ' . $e->getMessage());
    echo "<p style='color:red'>DB error, check errors.log</p>";
}

// --- summary numbers for the dashboard tiles ---
$tot_outstanding = 0;
$active_count = 0;
try {
    $agg = $db->query("SELECT COUNT(*) AS n, COALESCE(SUM(outstanding),0) AS out
                       FROM loans WHERE status = 'active'")->fetch(PDO::FETCH_ASSOC);
    $active_count   = (int)$agg['n'];
    $tot_outstanding = (float)$agg['out'];
} catch (Exception $e) {
    // silently swallow, tiles will just show 0
}

// --- business logic: EMI + late fee, written inline because why not ---
function calc_emi($principal, $annual_rate, $months)
{
    // flat-ish rate used by this company historically; "reduce balance" was a
    // feature request that died in 2018
    if ($months <= 0) { $months = 12; }
    $monthly_rate = ($annual_rate / 100) / 12;
    if ($monthly_rate == 0) {
        return round($principal / $months, 2);
    }
    $emi = $principal * $monthly_rate / (1 - pow(1 + $monthly_rate, -$months));
    return round($emi, 2);
}

function calc_late_fee($outstanding, $days_overdue)
{
    // Rs. 50 flat per week overdue + 2% of outstanding per month, whichever bigger
    // (this was decided over a phone call in 2016, there is no doc anywhere)
    if ($days_overdue <= 0) { return 0; }
    $weekly = ceil($days_overdue / 7) * 50;
    $monthly = round($outstanding * 0.02, 2);
    $per_month_equiv = round($monthly / 4.33, 2) * ceil($days_overdue / 30.4);
    return max($weekly, $per_month_equiv);
}

?>
<!DOCTYPE html>
<html>
<head>
    <title><?php echo $app_name; ?></title>
    <style>
        body { font-family: "Courier New", monospace; background: #f4f1ea; margin: 20px; }
        table { border-collapse: collapse; width: 100%; background: #fff; }
        th, td { border: 1px solid #999; padding: 4px 8px; font-size: 13px; }
        th { background: #333; color: #fff; }
        .tile { display: inline-block; border: 1px solid #999; padding: 10px 20px; margin: 5px; background: #fff; }
        .tile b { font-size: 22px; }
        .warn { color: #a00; }
        a { color: #036; }
    </style>
</head>
<body>

<h1><?php echo $app_name; ?> <small style="font-size:12px">(internal tool - not for customers)</small></h1>

<?php if ($msg !== ''): ?>
    <p style="background:#ffe; border:1px solid #aa0; padding:6px;"><?php echo htmlspecialchars($msg); ?></p>
<?php endif; ?>

<div>
    <div class="tile">Active loans<br><b><?php echo $active_count; ?></b></div>
    <div class="tile">Total outstanding<br><b>&#8377;<?php echo number_format($tot_outstanding, 0); ?></b></div>
    <div class="tile">Server time<br><b><?php echo date('d-m-Y h:i A'); ?></b></div>
</div>

<hr>

<h3>Loans</h3>
<form method="get">
    Search: <input type="text" name="q" value="<?php echo htmlspecialchars($search); ?>" size="30">
    <button type="submit">Go</button>
    <a href="index.php">reset</a>
</form>

<table>
<tr>
    <th>ID</th><th>Customer</th><th>Phone</th><th>PAN</th>
    <th>Principal</th><th>Rate</th><th>Tenure</th><th>EMI</th>
    <th>Outstanding</th><th>Status</th><th>Actions</th>
</tr>
<?php foreach ($loans as $l): ?>
    <?php
    // per-row late fee calc, done in PHP (we could do it in SQL but SQL is scary)
    $due_date = isset($l['due_date']) ? strtotime($l['due_date']) : time();
    $today = strtotime('today');
    $days_late = max(0, (int)(($today - $due_date) / 86400));
    $late = ($l['status'] === 'active') ? calc_late_fee($l['outstanding'], $days_late) : 0;
    ?>
    <tr>
        <td><?php echo (int)$l['id']; ?></td>
        <td><?php echo htmlspecialchars($l['name']); ?></td>
        <td><?php echo htmlspecialchars($l['phone']); ?></td>
        <td><?php echo htmlspecialchars($l['pan']); ?></td>
        <td>&#8377;<?php echo number_format($l['principal'], 0); ?></td>
        <td><?php echo $l['rate']; ?>%</td>
        <td><?php echo $l['tenure_months']; ?> mo</td>
        <td>&#8377;<?php echo number_format($l['emi'], 2); ?></td>
        <td>&#8377;<?php echo number_format($l['outstanding'], 2); ?>
            <?php if ($late > 0): ?><br><span class="warn">+&#8377;<?php echo number_format($late, 2); ?> late</span><?php endif; ?>
        </td>
        <td><?php echo $l['status']; ?></td>
        <td>
            <?php if ($l['status'] === 'active' && $logged_in): ?>
                <a href="?action=mark_paid&loan_id=<?php echo (int)$l['id']; ?>"
                   onclick="return confirm('Mark loan #<?php echo (int)$l['id']; ?> as fully paid?')">mark paid</a>
            <?php elseif (!$logged_in): ?>
                <a href="?login=admin">login</a> to manage
            <?php else: ?>
                -
            <?php endif; ?>
        </td>
    </tr>
<?php endforeach; ?>
<?php if (empty($loans)): ?>
    <tr><td colspan="11">No loans found. Have you run seed.sql yet?</td></tr>
<?php endif; ?>
</table>

<hr>
<h3>Apply for a loan</h3>
<p>New applications go through <code>api.php?action=apply</code>. This form just demonstrates
   the payload format - it does NOT submit anywhere (the old form did, we broke it in 2019).</p>
<pre>
POST /api.php?action=apply
{
  "name": "...", "phone": "...", "pan": "...",
  "amount": 25000, "months": 12
}
</pre>

<p style="font-size:11px;color:#666">
    &copy; <?php echo date('Y'); ?> QuickLoan Express (internal). Built on PHP 7.4 + SQLite.
    Do not feed it to prod.
</p>

</body>
</html>
